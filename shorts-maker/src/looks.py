"""Оформление роликов: свои цвета, шрифт, логотип и музыка.

Годится для чего угодно: свой канал, учебные ролики, хобби, ролики для заказчика.
Каждое оформление — папка assets/looks/<имя>/ с файлом look.json:

  {
    "name": "Мой канал",
    "colors": { "text": "#FFFFFF", "accent": "#FF6A00" },
    "font": "font.ttf",
    "logo": "logo.png"
  }

Все поля необязательные. Музыка — любые аудиофайлы в той же папке.
"""
from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass, replace
from pathlib import Path

import config
from config import RenderSettings, SubtitleStyle
from src import PipelineError

LOOK_FILE = "look.json"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class Look:
    id: str
    name: str
    text_color: str | None = None  # уже в формате ASS
    accent_color: str | None = None
    font: Path | None = None
    font_name: str = ""
    logo: Path | None = None
    music: tuple[Path, ...] = ()


def _folders() -> list[Path]:
    if not config.LOOKS_DIR.is_dir():
        return []
    return sorted(p for p in config.LOOKS_DIR.iterdir() if (p / LOOK_FILE).is_file())


def _read(folder: Path) -> dict:
    path = folder / LOOK_FILE
    try:
        if path.stat().st_size > 100_000:
            raise ValueError("файл слишком большой")
        data = json.loads(path.read_text(encoding="utf-8-sig"))  # Блокнот может добавить BOM
    except (OSError, ValueError) as error:
        raise PipelineError(f"Не читается {folder.name}/{LOOK_FILE}: {error}") from error
    if not isinstance(data, dict):
        raise PipelineError(f"В {folder.name}/{LOOK_FILE} должен быть объект в фигурных скобках.")
    return data


def _title(data: dict, folder: Path) -> str:
    name = data.get("name")
    return name.strip()[:60] if isinstance(name, str) and name.strip() else folder.name


def available() -> list[dict]:
    """Список для интерфейса. Сломанное оформление тоже показываем — ошибка всплывёт при выборе."""
    items = []
    for folder in _folders():
        try:
            title = _title(_read(folder), folder)
        except PipelineError:
            title = f"{folder.name} (ошибка в {LOOK_FILE})"
        items.append({"id": folder.name, "name": title})
    return items


def _ass_color(value, label: str) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise PipelineError(f"Цвет «{label}» пиши так: #FF6A00.")
    red, green, blue = value[1:3], value[3:5], value[5:7]
    return f"&H00{blue}{green}{red}".upper()


def _file(folder: Path, value, extensions: set[str], label: str) -> Path | None:
    if value in (None, ""):
        return None
    # только имя файла внутри папки оформления, без путей
    if not isinstance(value, str) or Path(value).name != value or Path(value).suffix.lower() not in extensions:
        raise PipelineError(f"«{label}»: нужно имя файла из этой же папки ({', '.join(sorted(extensions))}).")
    path = folder / value
    if not path.is_file():
        raise PipelineError(f"«{label}»: в папке {folder.name} нет файла {value}.")
    return path.resolve()


def font_family(path: Path) -> str:
    """Полное имя шрифта из таблицы name файла TTF/OTF — по нему субтитры находят шрифт."""
    try:
        data = path.read_bytes()
        tables = struct.unpack(">H", data[4:6])[0]
        for index in range(tables):
            tag, _, offset, _ = struct.unpack(">4sIII", data[12 + index * 16:28 + index * 16])
            if tag == b"name":
                break
        else:
            raise ValueError("нет таблицы name")
        _, count, strings = struct.unpack(">HHH", data[offset:offset + 6])
        names: dict[int, str] = {}
        for index in range(count):
            platform, _, language, name_id, length, start = struct.unpack(
                ">6H", data[offset + 6 + index * 12:offset + 18 + index * 12])
            # берём английскую запись для Windows
            if platform == 3 and language == 0x409 and name_id in (1, 4):
                begin = offset + strings + start
                names[name_id] = data[begin:begin + length].decode("utf-16-be")
        name = (names.get(4) or names.get(1) or "").replace(",", " ").strip()
        if not name:
            raise ValueError("в файле нет имени шрифта")
        return name
    except (OSError, ValueError, struct.error, UnicodeDecodeError) as error:
        raise PipelineError(f"Не удалось прочитать шрифт {path.name}: {error}") from error


def load(look_id: str) -> Look:
    folder = next((p for p in _folders() if p.name == look_id), None)
    if folder is None:
        raise PipelineError(f"Нет оформления «{look_id}» в {config.LOOKS_DIR}.")
    data = _read(folder)
    colors = data.get("colors") or {}
    if not isinstance(colors, dict):
        raise PipelineError("«colors» — это объект: {\"text\": \"#FFFFFF\", \"accent\": \"#FF6A00\"}.")
    font = _file(folder, data.get("font"), {".ttf", ".otf"}, "font")
    return Look(
        id=folder.name,
        name=_title(data, folder),
        text_color=_ass_color(colors.get("text"), "text"),
        accent_color=_ass_color(colors.get("accent"), "accent"),
        font=font,
        font_name=font_family(font) if font else "",
        logo=_file(folder, data.get("logo"), IMAGE_EXTENSIONS, "logo"),
        music=tuple(sorted(p.resolve() for p in folder.glob("*") if p.suffix.lower() in config.AUDIO_EXTENSIONS)),
    )


def apply(look: Look, style: SubtitleStyle, settings: RenderSettings) -> tuple[SubtitleStyle, RenderSettings]:
    changes: dict = {}
    if look.text_color:
        changes["text_color"] = look.text_color
    if look.accent_color:
        changes["active_color"] = look.accent_color
    if look.font:
        changes.update(font_file=str(look.font), font_name=look.font_name)  # полный путь к файлу
    # без случайной цветокоррекции и зума: иначе свои цвета и логотип «плывут»
    return replace(style, **changes), replace(settings, uniquify=False)
