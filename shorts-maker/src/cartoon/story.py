"""Рассказ → сценарий мультика (пишет Gemini или Ollama)."""
from __future__ import annotations

import json
import re

import config
from src import PipelineError
from src.cartoon import script
from src.script_gen import ask_raw

PROMPT_FILE = config.ROOT / "prompts" / "cartoon.txt"
MAX_STORY = 4000
ATTEMPTS = 3


def tidy(data):
    """Мелкие промахи нейросети исправляем сами, чтобы не просить всё заново."""
    if not isinstance(data, dict) or not isinstance(data.get("characters"), dict):
        return data
    for item in data["characters"].values():
        if isinstance(item, dict) and item.get("color") not in (None, *script.art.COLORS):
            item.pop("color")
    for scene in data.get("scenes") if isinstance(data.get("scenes"), list) else []:
        if not isinstance(scene, dict):
            continue
        cast = [c.get("id") for c in scene.get("cast", []) if isinstance(c, dict)]
        props = []
        for prop in scene.get("props") if isinstance(scene.get("props"), list) else []:
            if not isinstance(prop, dict):
                continue
            props.append(prop.get("item"))
            if isinstance(prop.get("label"), str):
                prop["label"] = prop["label"][:12]
            if prop.get("color") not in (None, *script.art.COLORS):
                prop.pop("color")
            if isinstance(prop.get("holders"), list):
                prop["holders"] = [who for who in prop["holders"] if who in cast][:2]
        for step in scene.get("steps") if isinstance(scene.get("steps"), list) else []:
            if not isinstance(step, dict):
                continue
            if "say" in step and step.get("look") not in (None, "viewer", *cast, *props):
                step.pop("look")
            if step.get("do") == "banner" and isinstance(step.get("lines"), list):
                step["lines"] = [str(line)[:30] for line in step["lines"][:3]]
    return data


def parse(answer: str) -> dict:
    """Ответ нейросети → проверенный сценарий в том же виде, что и файл."""
    match = re.search(r"\{.*\}", answer, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if data is None:
        raise PipelineError("Нейросеть вернула не JSON.")
    data = tidy(data)
    script.validate(data)
    return data


def write_script(story: str, provider: str) -> dict:
    story = story.strip()[:MAX_STORY].replace("<рассказ>", "").replace("</рассказ>", "")
    if not story:
        raise PipelineError("Напиши рассказ.")
    try:
        system = PROMPT_FILE.read_text(encoding="utf-8")
    except OSError as error:
        raise PipelineError(f"Не найдена инструкция сценариста: {PROMPT_FILE}") from error
    request = f"Сделай мультик по этому рассказу.\n<рассказ>\n{story}\n</рассказ>"
    problem = ""
    for _ in range(ATTEMPTS):
        answer = ask_raw(request + problem, provider, system=system, json_mode=True)
        try:
            return parse(answer)
        except PipelineError as error:  # объясняем нейросети, что не так, и просим ещё раз
            last = error
            problem = f"\n\nПрошлый твой ответ не подошёл: {error}\nИсправь это и пришли весь JSON заново."
    raise PipelineError(f"Нейросеть не смогла составить сценарий. {last} Попробуй ещё раз или упрости рассказ.")
