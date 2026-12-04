"""Сценарий мультика: только данные (JSON). Всё проверяется — файл может написать кто угодно."""
from __future__ import annotations

import json
from pathlib import Path

from src import PipelineError
from src.cartoon import art

MAX_SCENES, MAX_STEPS, MAX_LINE, MAX_SPEECH = 12, 24, 300, 2000
PLACES = {"left": 242, "center": 540, "right": 838}
# голос: имя edge-tts и во сколько раз поднять тон
VOICES = {
    "man": ("ru-RU-DmitryNeural", 1.0),
    "woman": ("ru-RU-SvetlanaNeural", 1.0),
    "funny": ("ru-RU-DmitryNeural", 1.2),
    "child": ("ru-RU-SvetlanaNeural", 1.18),
    "deep": ("ru-RU-DmitryNeural", 0.85),
}
ACTIONS = ("say", "wait", "enter", "exit", "jump", "surprise", "wave", "mood", "look", "take", "zoom", "banner")
MOODS = {"happy": 1.0, "normal": 0.0, "sad": -1.0}
NARRATOR = "narrator"


def _fail(where: str, message: str):
    raise PipelineError(f"Сценарий, {where}: {message}")


def _choice(value, allowed, where: str, label: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        _fail(where, f"{label} «{value}» не знаю. Можно: {', '.join(allowed)}.")
    return value


def _text(value, limit: int, where: str, label: str, empty: bool = False) -> str:
    if not isinstance(value, str) or (not value.strip() and not empty):
        _fail(where, f"нужно поле «{label}» с текстом.")
    value = " ".join(value.split())
    if len(value) > limit:
        _fail(where, f"«{label}» длиннее {limit} знаков.")
    return value


def _list(value, limit: int, where: str, label: str) -> list:
    if not isinstance(value, list) or len(value) > limit:
        _fail(where, f"«{label}» — это список не длиннее {limit}.")
    return value


def _dict(value, where: str) -> dict:
    if not isinstance(value, dict):
        _fail(where, "тут нужен объект в фигурных скобках.")
    return value


def _color(value, where: str) -> str | None:
    return None if value is None else art.COLORS[_choice(value, tuple(art.COLORS), where, "цвет")]


def validate(data) -> dict:
    data = _dict(data, "начало")
    characters = {}
    source = _dict(data.get("characters"), "characters")
    if not 1 <= len(source) <= 8:
        _fail("characters", "персонажей должно быть от 1 до 8.")
    for name, item in source.items():
        where = f"персонаж {name}"
        item = _dict(item, where)
        if name in (NARRATOR, "all", "viewer", "none") or name in art.PROPS or not 1 <= len(name) <= 20:
            _fail(where, "выбери другое имя.")
        characters[name] = {
            "kind": _choice(item.get("kind"), tuple(art.CHARACTERS), where, "вид"),
            "voice": _choice(item.get("voice", "man"), tuple(VOICES), where, "голос"),
            "color": _color(item.get("color"), where),
        }

    scenes, speech = [], 0
    for number, scene in enumerate(_list(data.get("scenes"), MAX_SCENES, "начало", "scenes"), 1):
        where = f"сцена {number}"
        scene = _dict(scene, where)
        cast, places = {}, set()
        for item in _list(scene.get("cast", []), len(PLACES), where, "cast"):
            item = _dict(item, where)
            who = _choice(item.get("id"), tuple(characters), where, "персонаж")
            place = _choice(item.get("at"), tuple(PLACES), where, "место")
            if who in cast or place in places:
                _fail(where, "один персонаж или одно место указаны дважды.")
            cast[who] = place
            places.add(place)

        props = {}
        for item in _list(scene.get("props", []), 4, where, "props"):
            item = _dict(item, where)
            kind = _choice(item.get("item"), tuple(art.PROPS), where, "предмет")
            if kind in props:
                _fail(where, f"предмет {kind} указан дважды.")
            holders = _list(item.get("holders", []), 2, where, "holders")
            for who in holders:
                _choice(who, tuple(cast), where, "держит")
            props[kind] = {
                "at": _choice(item.get("at", "center"), tuple(PLACES), where, "место"),
                "label": _text(item.get("label", ""), 12, where, "label", empty=True),
                "color": _color(item.get("color"), where),
                "holders": list(dict.fromkeys(holders)),
            }

        steps = []
        for index, step in enumerate(_list(scene.get("steps"), MAX_STEPS, where, "steps"), 1):
            spot = f"{where}, шаг {index}"
            step = _dict(step, spot)
            found = [key for key in ("say", "do") if key in step]
            if len(found) != 1:
                _fail(spot, "в шаге должно быть либо «say», либо «do».")
            action = "say" if found[0] == "say" else _choice(step["do"], ACTIONS[1:], spot, "действие")
            clean = {"do": action}
            if action == "say":
                clean["who"] = _choice(step["say"], (*cast, NARRATOR), spot, "говорит")
                clean["text"] = _text(step.get("text"), MAX_LINE, spot, "text")
                speech += len(clean["text"])
                if "look" in step:
                    clean["look"] = _choice(step["look"], (*cast, *props, "viewer"), spot, "смотрит на")
            elif action in ("enter", "exit", "jump", "surprise", "wave", "mood", "look", "take"):
                clean["who"] = _choice(step.get("who"), (*cast, "all"), spot, "who")
                if action == "enter":
                    clean["from"] = _choice(step.get("from", "left"), ("left", "right"), spot, "откуда")
                elif action == "exit":
                    clean["to"] = _choice(step.get("to", "right"), ("left", "right"), spot, "куда")
                elif action == "mood":
                    clean["mood"] = _choice(step.get("mood"), tuple(MOODS), spot, "настроение")
                elif action == "look":
                    clean["to"] = _choice(step.get("to"), (*cast, *props, "viewer"), spot, "смотрит на")
                elif action == "take":
                    clean["item"] = _choice(step.get("item"), tuple(props), spot, "предмет")
                    if clean["who"] == "all":
                        _fail(spot, "предмет берёт кто-то один.")
            elif action == "zoom":
                clean["to"] = _choice(step.get("to"), (*cast, *props, "none"), spot, "куда наезд")
            elif action == "banner":
                lines = _list(step.get("lines"), 3, spot, "lines")
                clean["lines"] = [_text(line, 30, spot, "lines") for line in lines]
                if not clean["lines"]:
                    _fail(spot, "в плашке нужна хотя бы одна строка.")
            if action in ("wait", "banner"):
                seconds = step.get("seconds", 1.0 if action == "wait" else 2.5)
                if not isinstance(seconds, (int, float)) or not 0.1 <= seconds <= 8:
                    _fail(spot, "seconds — число от 0.1 до 8.")
                clean["seconds"] = float(seconds)
            steps.append(clean)
        if not steps:
            _fail(where, "нет ни одного шага.")

        scenes.append({
            "background": _choice(scene.get("background"), tuple(art.BACKGROUNDS), where, "фон"),
            "cast": cast, "props": props, "steps": steps,
        })
    if not scenes:
        _fail("начало", "нет ни одной сцены.")
    if speech > MAX_SPEECH:
        _fail("начало", f"реплик всего {speech} знаков, можно до {MAX_SPEECH}.")

    return {
        "title": _text(data.get("title", "Мультик"), 100, "начало", "title"),
        "subtitles": data.get("subtitles", True) is not False,
        "ad": data.get("ad", False) is True,
        "characters": characters,
        "scenes": scenes,
    }


def load(path: Path) -> dict:
    try:
        if path.stat().st_size > 200_000:
            raise ValueError("файл слишком большой")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise PipelineError(f"Не удалось прочитать сценарий {path}: {error}") from error
    return validate(data)
