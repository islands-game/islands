"""Фоновая дорожка по сценам: background_track.mp4, 1080×1920, 30 кадров в секунду, без звука.

Каскад для каждой сцены:
  1. вертикальное видео Pixabay по stock_keywords, обрезанное под длину сцены,
     а если вертикального нет — горизонтальное с обрезкой по центру;
  2. если не вышло — картинка ИИ с Pollinations.ai по image_prompt;
  3. картинка превращается в видео с плавным наездом камеры (эффект Ken Burns).
Если не вышло ничего, сцена берёт материал соседней, а в крайнем случае — свой фон из assets.

Отдельный запуск:  python main.py background план.json -o output/background_track.mp4

image_prompt уходит на сторонний сервер Pollinations, поэтому личных данных в нём быть не должно.
"""
from __future__ import annotations

import logging
import random
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import requests
from tqdm import tqdm

import config
from src import PipelineError, stock
from src.ffmpeg_utils import find_ffmpeg

WIDTH, HEIGHT, FPS = 1080, 1920, 30
# Адрес без ключа. Сервис может его закрыть или начать требовать ключ — тогда сработает запасной вариант.
POLLINATIONS_URL = "https://image.pollinations.ai/prompt/{prompt}"
CONNECT_TIMEOUT = 10  # секунд на соединение
READ_TIMEOUT = 120  # сколько ждать очередную порцию (картинка рисуется долго)
DOWNLOAD_DEADLINE = 180  # всего на одно скачивание картинки
ATTEMPTS = 3
IMAGE_INTERVAL = 46  # бесплатно без ключа: 1 картинка в 45 секунд с одного адреса
MAX_IMAGE_BYTES = 20 * 1024 * 1024
FFMPEG_TIMEOUT = 300  # на одну сцену
ZOOM = 0.15  # насколько приближается картинка за сцену


class _ConsoleHandler(logging.Handler):
    """Пишет в консоль так, чтобы не ломать полоски прогресса."""

    def emit(self, record: logging.LogRecord) -> None:
        tqdm.write(self.format(record))


log = logging.getLogger("shorts.background")
if not log.handlers:
    handler = _ConsoleHandler()
    handler.setFormatter(logging.Formatter("[фон] %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


@dataclass
class Source:
    """Чем будет заполнена сцена."""

    path: Path
    kind: str  # video — стоковый ролик, image — картинка ИИ, own — свой фон
    credit: str = ""


@dataclass
class Track:
    path: Path
    credits: list[str] = field(default_factory=list)
    kinds: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- источники

def _from_pixabay(scene: dict, seconds: float, used: set, target: Path) -> Source | None:
    keywords = scene.get("stock_keywords") or []
    if not keywords:
        log.info("  Pixabay: у сцены нет ключевых слов")
        return None
    log.info("  Pixabay: ищу %s", ", ".join(keywords))
    try:
        # сначала вертикальное по всем словам, и только потом горизонтальное (второй поиск берётся из кэша)
        found = stock.find_video(keywords, seconds, used, vertical_only=True)
        if not found:
            found = stock.find_video(keywords, seconds, used)
            if found:
                log.info("  Pixabay: вертикального нет, беру горизонтальное и обрезаю по центру")
        if not found:
            log.info("  Pixabay: ничего не нашлось")
            return None
        video, file = found
        used.add(video.get("id"))
        log.info("  Pixabay: скачиваю %sx%s", file["width"], file["height"])
        stock.download(file["url"], target)
    except (PipelineError, OSError) as error:
        target.unlink(missing_ok=True)
        log.warning("  Pixabay не помог: %s", error)
        return None
    author = video.get("user") or "автор не указан"
    page = video.get("pageURL") or "https://pixabay.com"
    return Source(target, "video", f"video by {author} via Pixabay — {page}")


class _Busy(Exception):
    """Сервис занят или исчерпан бесплатный лимит — стоит подождать и повторить."""


_last_request: float | None = None  # когда в последний раз просили картинку


def _wait_turn() -> None:
    global _last_request
    if _last_request is not None:
        pause = IMAGE_INTERVAL - (time.monotonic() - _last_request)
        if pause > 0:
            log.info("  Pollinations: жду %.0f с из-за бесплатного лимита", pause)
            time.sleep(pause)
    _last_request = time.monotonic()


def _download_image(url: str, params: dict, target: Path) -> None:
    started = time.monotonic()
    with requests.get(url, params=params, stream=True, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)) as response:
        code = response.status_code
        # 402 бывает двух видов: «подожди» (FREE_LIMIT) и «нужна оплата»
        if code == 429 or code >= 500 or (code == 402 and "FREE_LIMIT" in response.text):
            raise _Busy(f"код {code}")
        response.raise_for_status()
        if not response.headers.get("Content-Type", "").startswith("image/"):
            raise PipelineError("вместо картинки пришло что-то другое")
        size = 0
        with target.open("wb") as file:
            for chunk in response.iter_content(1 << 16):
                size += len(chunk)
                if size > MAX_IMAGE_BYTES:
                    raise PipelineError("картинка слишком большая")
                if time.monotonic() - started > DOWNLOAD_DEADLINE:
                    raise requests.Timeout("скачивание идёт слишком долго")
                file.write(chunk)
    if not size:
        raise PipelineError("пришёл пустой файл")


def _from_pollinations(scene: dict, target: Path, seed: int) -> Source | None:
    prompt = (scene.get("image_prompt") or ", ".join(scene.get("stock_keywords") or [])).strip()[:1500]
    if not prompt:
        log.info("  Pollinations: нет описания картинки")
        return None
    url = POLLINATIONS_URL.format(prompt=quote(prompt, safe=""))  # safe="": «/» в тексте не ломает адрес
    # seed не меняется при повторах, чтобы получить ту же уже начатую картинку
    params = {"width": WIDTH, "height": HEIGHT, "model": "flux", "nologo": "true", "safe": "true", "seed": seed}
    for attempt in range(1, ATTEMPTS + 1):
        log.info("  Pollinations: рисую картинку (попытка %s из %s, это может занять минуту)", attempt, ATTEMPTS)
        _wait_turn()
        try:
            _download_image(url, params, target)
            return Source(target, "image", "картинка ИИ — Pollinations.ai")
        except _Busy as error:
            log.warning("  Pollinations занят или лимит исчерпан (%s)", error)
        except requests.HTTPError as error:  # 401/403, платный отказ и т.п. — повторять бесполезно
            log.warning("  Pollinations ответил кодом %s", error.response.status_code)
            break
        except (requests.Timeout, requests.ConnectionError) as error:
            log.warning("  Pollinations: нет ответа (%s)", type(error).__name__)
        except (requests.RequestException, PipelineError, OSError) as error:
            log.warning("  Pollinations: %s", error)
            break
    target.unlink(missing_ok=True)
    return None


# ---------------------------------------------------------------- кусочки видео

def _ffmpeg(args: list[str]) -> None:
    command = [find_ffmpeg(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", *args]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=FFMPEG_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise PipelineError(f"FFmpeg не уложился в {FFMPEG_TIMEOUT} с") from error
    if result.returncode != 0:
        raise PipelineError("FFmpeg: " + "\n".join(result.stderr.strip().splitlines()[-5:]))


def _fill(width: int, height: int) -> str:
    """Заполнить кадр целиком с обрезкой по центру."""
    return f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"


def render_segment(source: Source, frames: int, target: Path, transition: str = "cut", variant: int = 0) -> None:
    """Один кусочек ровно в `frames` кадров. Все кусочки кодируются одинаково, чтобы склеиться без швов."""
    if source.kind == "image":
        # Картинку сначала увеличиваем вдвое: иначе zoompan дрожит на целых пикселях.
        progress = f"on/{max(1, frames - 1)}"
        zoom = f"1+{ZOOM}*{progress}" if variant % 2 == 0 else f"{1 + ZOOM}-{ZOOM}*{progress}"
        inputs = ["-i", str(source.path)]
        chain = [
            _fill(WIDTH * 2, HEIGHT * 2),
            f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}",
        ]
    else:
        # короткий ролик зацикливается, длинный обрезается
        inputs = ["-stream_loop", "-1", "-t", f"{frames / FPS + 0.5:.3f}", "-i", str(source.path)]
        chain = [_fill(WIDTH, HEIGHT), f"fps={FPS}"]
    if transition != "cut":  # fade и dissolve — короткое проявление из чёрного
        chain.append("fade=t=in:st=0:d=0.25")
    chain.append("format=yuv420p")
    _ffmpeg([*inputs, "-vf", ",".join(chain), "-frames:v", str(frames), "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", str(FPS), str(target)])


def _concat(segments: list[Path], output: Path, work_dir: Path) -> None:
    listing = work_dir / "segments.txt"
    # имена без путей: список лежит рядом с кусочками, кириллицу экранировать не нужно
    listing.write_text("".join(f"file '{s.name}'\n" for s in segments), encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(output)])


def _own_background(background: Path | None, seed: int) -> Source | None:
    files = sorted(p for p in config.BACKGROUNDS_DIR.glob("*") if p.suffix.lower() in config.VIDEO_EXTENSIONS)
    path = background or (random.Random(seed).choice(files) if files else None)
    return Source(Path(path).resolve(), "own") if path else None


# ---------------------------------------------------------------- вся дорожка

def build_background_track(
    scenes: list[dict],
    output: Path,
    work_dir: Path,
    durations: list[float] | None = None,
    background: Path | None = None,
    seed: int | None = None,
) -> Track:
    """Собирает фон для списка сцен.

    scenes    — словари с narration, image_prompt, stock_keywords, duration_sec;
    durations — точные длины сцен (например, по озвучке); без них берётся duration_sec;
    background — свой запасной фон, если из интернета не пришло ничего.
    """
    if not scenes:
        raise PipelineError("Список сцен пуст.")
    if durations is None:
        durations = [scene.get("duration_sec") or 5 for scene in scenes]
    if len(durations) != len(scenes) or any(not isinstance(d, (int, float)) or d <= 0 for d in durations):
        raise PipelineError("Для каждой сцены нужна длительность больше нуля.")

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    seed = seed if seed is not None else random.randrange(1_000_000)

    # номера кадров считаются от начала ролика — округление не накапливается
    borders, elapsed = [0], 0.0
    for seconds in durations:
        elapsed += seconds
        borders.append(max(borders[-1] + 1, round(elapsed * FPS)))
    frames = [end - start for start, end in zip(borders, borders[1:])]

    sources: list[Source | None] = []
    segments: list[Path | None] = [None] * len(scenes)
    used: set = set()

    def try_segment(index: int, source: Source) -> bool:
        target = work_dir / f"segment{index + 1:02}.mp4"
        try:
            render_segment(source, frames[index], target, scenes[index].get("transition_in", "cut"), index)
        except (PipelineError, OSError) as error:
            log.warning("  не удалось обработать файл: %s", error)
            target.unlink(missing_ok=True)
            return False
        segments[index] = target
        return True

    for index, scene in enumerate(scenes):
        number = index + 1
        log.info("Сцена %s из %s, %.1f с", number, len(scenes), frames[index] / FPS)
        source = _from_pixabay(scene, durations[index], used, work_dir / f"stock{number:02}.mp4")
        if source and not try_segment(index, source):
            source = None  # битый ролик — идём к картинке
        if not source:
            source = _from_pollinations(scene, work_dir / f"image{number:02}.jpg", seed + index)
            if source and not try_segment(index, source):
                source = None
        sources.append(source)
        log.info("  готово: %s", {"video": "видео Pixabay", "image": "картинка с наездом"}[source.kind]
                 if source else "ничего не получилось, заполню позже")

    # пустые сцены берут материал соседней
    spare = next((s for s in sources if s), None) or _own_background(background, seed)
    for index, source in enumerate(sources):
        if source:
            spare = source
        elif not spare or not try_segment(index, spare):
            raise PipelineError(
                f"Для сцены {index + 1} не нашлось ни видео, ни картинки, а запасного фона нет. "
                "Проверь интернет и ключ Pixabay или положи видео в assets/backgrounds."
            )
        else:
            log.warning("Сцена %s: использую %s", index + 1,
                        "свой фон" if spare.kind == "own" else "материал соседней сцены")

    log.info("Склеиваю %s сцен в %s", len(segments), Path(output).name)
    output = Path(output).resolve()
    _concat([s for s in segments if s], output, work_dir)
    log.info("Фон готов: %.1f с, %sx%s, %s кадров/с", borders[-1] / FPS, WIDTH, HEIGHT, FPS)
    return Track(
        output,
        [f"Сцена {n}: {s.credit}" for n, s in enumerate(sources, 1) if s and s.credit],
        [s.kind if s else "reused" for s in sources],
    )
