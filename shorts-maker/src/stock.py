"""Стоковые видео Pixabay для сцен. Ключ бесплатный: https://pixabay.com/api/docs/

Правила API: показывать, откуда видео; хранить ответы поиска сутки; не качать массово.
Лимит по умолчанию — 100 запросов в минуту.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import requests

import config
from src import PipelineError, keys

SEARCH_URL = "https://pixabay.com/api/videos/"
CACHE_SECONDS = 24 * 60 * 60
MAX_BYTES = 150 * 1024 * 1024
DOWNLOAD_DEADLINE = 180  # секунд на один файл
MAX_SIDE = 2600  # 4K не берём: несколько таких роликов сразу не влезут в память


def _request(query: str, per_page: int) -> list[dict]:
    key = keys.get("PIXABAY_API_KEY")
    if not key:
        raise PipelineError("Нет ключа Pixabay. Добавь его на вкладке «Ключи» или переменной PIXABAY_API_KEY.")
    # ключ передаётся в адресе, поэтому тексты ошибок requests наружу не выводим
    try:
        response = requests.get(
            SEARCH_URL, params={"key": key, "q": query, "per_page": per_page, "safesearch": "true"}, timeout=30,
        )
    except requests.RequestException as error:
        raise PipelineError(f"Нет связи с Pixabay ({type(error).__name__}).") from None
    if response.status_code == 429:
        raise PipelineError("Pixabay: слишком много запросов, подожди минуту.")
    if response.status_code in (400, 401, 403):
        raise PipelineError(f"Pixabay не принял запрос (код {response.status_code}). Проверь ключ.")
    if not response.ok:
        raise PipelineError(f"Pixabay ответил кодом {response.status_code}.")
    try:
        return response.json()["hits"]
    except (ValueError, KeyError, TypeError):
        raise PipelineError("Pixabay вернул непонятный ответ.") from None


def _search(query: str) -> list[dict]:
    """Поиск с суточным кэшем (этого требуют правила Pixabay)."""
    query = query[:100].lower().strip()
    cache = config.TEMP_DIR / "pixabay" / f"{hashlib.sha256(query.encode()).hexdigest()[:32]}.json"
    try:
        if time.time() - cache.stat().st_mtime < CACHE_SECONDS:
            return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    hits = _request(query, 30)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(hits), encoding="utf-8")
    return hits


def check_pixabay() -> None:
    _request("nature", 3)  # без кэша: проверяется именно ключ


def best_file(video: dict) -> dict | None:
    """Самый лёгкий размер, которого хватает на кадр 1080×1920; иначе самый крупный из разумных."""
    files = [
        f for f in (video.get("videos") or {}).values()
        if str(f.get("url", "")).startswith("https://") and f.get("width") and f.get("height")
        and max(f["width"], f["height"]) <= MAX_SIDE
    ]
    if not files:
        return None

    def area(item: dict) -> int:
        return item["width"] * item["height"]

    enough = [f for f in files if f["height"] >= 1920 and f["width"] >= 1080]
    return min(enough, key=area) if enough else max(files, key=area)


def find_video(keywords: list[str], seconds: float, used: set,
               vertical_only: bool = False) -> tuple[dict, dict] | None:
    """Первый ещё не взятый ролик по ключевым словам: сначала вертикальные и не короче сцены."""
    for query in keywords:
        found = [(v, best_file(v)) for v in _search(query)]
        found = [(v, f) for v, f in found if f and v.get("id") not in used
                 and (not vertical_only or f["height"] > f["width"])]
        if found:
            # у поиска видео нет фильтра ориентации — выбираем сами, порядок по популярности сохраняется
            found.sort(key=lambda item: (item[1]["height"] <= item[1]["width"],
                                         item[0].get("duration", 0) < seconds))
            return found[0]
    return None


def download(link: str, target: Path) -> None:
    started = time.monotonic()
    try:
        with requests.get(link, stream=True, timeout=(10, 60)) as response:
            response.raise_for_status()
            size = 0
            with target.open("wb") as file:
                for chunk in response.iter_content(1 << 18):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise PipelineError("Стоковый файл слишком большой.")
                    if time.monotonic() - started > DOWNLOAD_DEADLINE:
                        raise PipelineError("Стоковое видео качается слишком долго.")
                    file.write(chunk)
    except requests.RequestException as error:
        raise PipelineError(f"Не получилось скачать стоковое видео: {error}") from error
