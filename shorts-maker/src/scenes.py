"""Ролик по плану: озвучка всего текста → время каждой сцены → фоновая дорожка → монтаж."""
from __future__ import annotations

import json
from pathlib import Path

from config import RenderSettings, SubtitleStyle
from src.background import build_background_track
from src.director import narration_text
from src.ffmpeg_utils import probe
from src.tts import Word, synthesize
from src.video_editor import render_video


def scene_durations(narrations: list[str], words: list[Word], total: float) -> list[float]:
    """Сколько секунд длится каждая сцена: граница — первое слово следующей сцены."""
    text = "\n".join(narrations).lower().replace("ё", "е")
    offsets, position = [], 0
    for narration in narrations:
        offsets.append(position)
        position += len(narration) + 1

    located: list[tuple[int, Word, float]] = []  # (место в тексте, слово, конец предыдущего)
    cursor, previous_end = 0, 0.0
    for word in words:
        index = text.find(word.text.lower().replace("ё", "е"), cursor)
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
                      music: Path | None = None, use_music: bool = True, seed: int | None = None, yo: bool = True,
                      logo: Path | None = None, label: str = "") -> Path:
    scenes = plan["scenes"]
    voice_path = job_dir / "voice.mp3"
    words = synthesize(narration_text(plan), voice_name, rate, voice_path, yo=yo)
    total = probe(voice_path).duration + settings.tail
    durations = scene_durations([s["narration"] for s in scenes], words, total)

    track = build_background_track(
        scenes, job_dir / "background_track.mp4", job_dir / "scenes",
        durations=durations, background=background, seed=seed,
    )
    result = render_video(
        voice_path, words, output, job_dir, settings, style,
        background=track.path, music=music, use_music=use_music, seed=seed, logo=logo, label=label,
    )
    result.with_suffix(".txt").write_text(narration_text(plan), encoding="utf-8")
    result.with_suffix(".json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if track.credits:
        result.with_suffix(".credits.txt").write_text("\n".join(track.credits) + "\n", encoding="utf-8")
    return result
