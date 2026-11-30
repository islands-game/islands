"""Буква «ё» перед озвучкой: ruaccent восстанавливает её там, где в тексте написано «е».

Ударения не расставляем: проверка на слух показала, что edge-tts не слушается ни заглавной
буквы («замОк»), ни значка ударения, а «все» и «всё» читает правильно.
Модели скачиваются один раз (около 150 МБ) в папку вне проекта.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache

from tqdm import tqdm

import config


@lru_cache(maxsize=1)
def _model():
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from ruaccent import RUAccent

    model = RUAccent()
    model.load(omograph_model_size=config.RUACCENT_MODEL, workdir=str(config.RUACCENT_DIR))
    return model


def restore(text: str) -> str:
    """Возвращает текст с «ё». Если ruaccent не работает, текст остаётся как был."""
    if not re.search("[Ее]", text):  # нет русской «е» — модель незачем и загружать
        return text
    try:
        tqdm.write("Расставляю букву «ё»...")
        model = _model()
        return "\n".join(model.process_yo(line) for line in text.split("\n"))
    except Exception as error:  # нет пакета, интернета при первой загрузке и т.п.
        tqdm.write(f"ВНИМАНИЕ: «ё» не расставлена ({type(error).__name__}: {error}).")
        return text
