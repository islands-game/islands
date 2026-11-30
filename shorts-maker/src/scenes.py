"""Ролик по плану: озвучка всего текста → время каждой сцены → стоки → монтаж."""
from __future__ import annotations

import json
import random
from pathlib import Path

from tqdm import tqdm

import config
from config import RenderSettings, SubtitleStyle
from src import PipelineError
from src.director import narration_text
from src.ffmpeg_utils import probe
from src.stock import fetch_clips, fill_gaps
from src.tts import Word, synthesize
from src.video_editor import pick_file, render_video


def scene_durations(narrations: list[str], words: list[Word], total: float) -> list[float]:
    """Сколько секунд длится каждая сцена: граница — первое слово следующей сцены."""
    text = "\n".join(narrations).lower()
    offsets, position = [], 0
    for narration in narrations:
        offsets.append(position)
        position += len(narration) + 1

    located: list[tuple[int, Word, float]] = []  # (место в тексте, слово, конец предыдущего)
    cursor, previous_end = 0, 0.0
    for word in words:
        index = text.find(word.text.lower(), cursor)
        if 0 <= index <= cursor + 80:
            located.append((index, word, previous_end))
            cursor = index + len(word.text)
        previous_end = word.end

    cuts = [0.0]
    for offset in offsets[1:]:
        first = next(((w, end) for index, w, end in located if index >= offset), None)
        cut = (first[1] + first[0].start) / 2 if first else total * offset / max(1, len(text))
        cuts.append(min(total, max(cut, cuts[-1] + 0.2)))
    cuts.append(total)
    return [max(0.2, b - a) for a, b in zip(cuts, cuts[1:])]


def produce_from_plan(plan: dict, voice_name: str, rate: str, output: Path, job_dir: Path,
                      settings: RenderSettings, style: SubtitleStyle, background: Path | None = None,
                      music: Path | None = None, use_music: bool = True, seed: int | None = None) -> Path:
    scenes = plan["scenes"]
    voice_path = job_dir / "voice.mp3"
    words = synthesize(narration_text(plan), voice_name, rate, voice_path)
    total = probe(voice_path).duration + settings.tail
    durations = scene_durations([s["narration"] for s in scenes], words, total)

    clips, credits = fetch_clips(scenes, durations, job_dir / "clips")
    filled = fill_gaps(clips)
    if filled is None:
        fallback = background or pick_file(config.BACKGROUNDS_DIR, config.VIDEO_EXTENSIONS, random.Random(seed))
        if fallback is None:
            raise PipelineError("Pixabay ничего не нашёл, а в папке фонов пусто. Поменяй ключевые слова сцен.")
        tqdm.write("Pixabay ничего не нашёл — использую свой фон.")
        filled = [fallback] * len(scenes)

    result = render_video(
        voice_path, words, output, job_dir, settings, style,
        music=music, use_music=use_music, seed=seed,
        scenes=[(clip, seconds, scene["transition_in"])
                for clip, seconds, scene in zip(filled, durations, scenes)],
    )
    result.with_suffix(".txt").write_text(narration_text(plan), encoding="utf-8")
    result.with_suffix(".json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if credits:
        result.with_suffix(".credits.txt").write_text(
            "Videos from Pixabay — https://pixabay.com\n" + "\n".join(credits) + "\n", encoding="utf-8")
    return result
