"""Движок: сценарий → озвучка → кадры → MP4.

Шаги сценария идут по очереди. Для каждого кадра по ним считается, где персонажи и куда смотрят;
взгляды, наклоны и брови меняются плавно (значение понемногу догоняет цель).
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np

import config
from src import PipelineError
from src.cartoon import art
from src.cartoon.draw import FPS, HEADER, HOME, WIDTH, HEIGHT, Frame, ellipse, rect
from src.cartoon.script import MOODS, NARRATOR, PLACES, VOICES
from src.ffmpeg_utils import find_ffmpeg, run_ffmpeg
from src.tts import Word, synthesize

MAX_SECONDS = 120
VOICE_CACHE = "cartoon_voices"
# сервис голосов отвечает не всегда: чем заменить, по порядку
BACKUP_VOICES = {
    "ru-RU-DmitryNeural": ("en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural"),
    "ru-RU-SvetlanaNeural": ("en-US-EmmaMultilingualNeural",),
}


class VoiceSilent(PipelineError):
    def __init__(self, voice: str, error: Exception):
        super().__init__(str(error))
        self.voice = voice
DURATIONS = {"enter": 1.1, "exit": 1.1, "jump": 0.8, "surprise": 1.0, "wave": 1.3, "mood": 0.4, "look": 0.6,
             "take": 0.9, "zoom": 1.3}


# ---------- голос ----------

def _voice(text: str, voice: str, factor: float, rate: str, yo: bool) -> tuple[Path, list[Word]]:
    """Озвучка с памятью: сервис часто молчит, незачем спрашивать одно и то же дважды."""
    folder = config.TEMP_DIR / VOICE_CACHE
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(json.dumps([text, voice, rate, yo]).encode("utf-8")).hexdigest()[:20]
    audio, memo = folder / f"{name}.mp3", folder / f"{name}.json"
    if audio.is_file() and memo.is_file():
        words = [Word(*item) for item in json.loads(memo.read_text(encoding="utf-8"))]
    else:
        try:
            # запасной голос выбираем сами, сразу для всех реплик: иначе герой заговорит двумя голосами
            words = synthesize(text, voice, rate, audio, fallback=False, yo=yo, timeout=40)
        except PipelineError as error:
            raise VoiceSilent(voice, error) from error
        memo.write_text(json.dumps([[w.text, w.start, w.end] for w in words], ensure_ascii=False), encoding="utf-8")
    if factor == 1.0:
        return audio, words
    tuned = folder / f"{name}_{round(factor * 100)}.wav"
    if not tuned.is_file():  # выше или ниже тон, длина та же
        subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-i", str(audio), "-af",
                        f"aresample=48000,asetrate={round(48000 * factor)},aresample=48000,atempo={1 / factor:.5f}",
                        str(tuned)], check=True)
    return tuned, words


def _loudness(path: Path) -> np.ndarray:
    """Громкость по кадрам от 0 до 1 — по ней открывается рот."""
    raw = subprocess.run([find_ffmpeg(), "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    sound = np.frombuffer(raw, dtype=np.int16).astype(float)
    step = 16000 // FPS
    levels = np.array([np.sqrt(np.mean(sound[i:i + step] ** 2)) for i in range(0, len(sound) - step, step)])
    if not len(levels):
        return np.zeros(1)
    return np.clip(levels / (np.percentile(levels, 92) + 1), 0, 1)


def _captions(words: list[Word]) -> list[tuple[float, str]]:
    """Делит реплику на куски, которые помещаются в одну строку."""
    chunks: list[tuple[float, str]] = []
    for word in words:
        if chunks and len(chunks[-1][1]) + len(word.text) < 28:
            chunks[-1] = (chunks[-1][0], f"{chunks[-1][1]} {word.text}")
        else:
            chunks.append((word.start, word.text))
    return chunks


# ---------- расписание ----------

def _schedule_with_backup(scenes: list[dict], characters: dict, rate: str, yo: bool):
    replaced: dict[str, str] = {}
    tried: dict[str, int] = {}
    while True:
        try:
            return _schedule(scenes, characters, rate, yo, replaced)
        except VoiceSilent as error:
            original = next((old for old, new in replaced.items() if new == error.voice), error.voice)
            backups = BACKUP_VOICES.get(original, ())
            number = tried.get(original, 0)
            if number >= len(backups):
                raise
            replaced[original], tried[original] = backups[number], number + 1
            print(f"ВНИМАНИЕ: голос {error.voice} не отвечает, беру запасной {backups[number]}.")


def _schedule(scenes: list[dict], characters: dict, rate: str, yo: bool,
              replaced: dict[str, str]) -> tuple[list[list[dict]], list]:
    """Назначает каждому шагу начало и длину. Возвращает шаги по сценам и список аудио."""
    clock, plan, sounds = 0.0, [], []
    narrator = VOICES["man"]
    for scene in scenes:
        start_of_scene = clock
        clock += 0.4
        steps = []
        for step in scene["steps"]:
            item = dict(step, start=clock)
            if step["do"] == "say":
                voice, factor = narrator if step["who"] == NARRATOR else VOICES[characters[step["who"]]["voice"]]
                path, words = _voice(step["text"], replaced.get(voice, voice), factor, rate, yo)
                length = words[-1].end
                item.update(levels=_loudness(path), captions=_captions(words), length=length + 0.35)
                sounds.append((path, clock))
            else:
                item["length"] = step.get("seconds") or DURATIONS[step["do"]]
            clock += item["length"]
            steps.append(item)
            if clock > MAX_SECONDS:
                raise PipelineError(f"Мультик длиннее {MAX_SECONDS} секунд — раздели его на части.")
        clock += 0.6
        # границы сцен — по целым кадрам
        clock = math.ceil(clock * FPS) / FPS
        scene_info = {"start": start_of_scene, "end": clock}
        plan.append([scene_info, *steps])
    return plan, sounds


# ---------- кадры ----------

def _smooth(t: float, start: float, length: float) -> float:
    value = min(1.0, max(0.0, (t - start) / length))
    return value * value * (3 - 2 * value)


def _mix(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def _names(step: dict, cast: dict) -> list[str]:
    return list(cast) if step["who"] == "all" else [step["who"]]


class Scene:
    def __init__(self, scene: dict, info: dict, steps: list[dict], characters: dict, subtitles: bool):
        self.scene, self.info, self.steps = scene, info, steps
        self.characters, self.subtitles = characters, subtitles
        self.cast: dict[str, str] = scene["cast"]
        # кто в начале сцены ещё за кадром: у него первым действием стоит enter
        self.outside = {}
        for name in self.cast:
            first = next((s for s in steps if s["do"] in ("enter", "exit") and name in _names(s, self.cast)), None)
            self.outside[name] = first if first and first["do"] == "enter" else None
        self.smoothed: dict[tuple, float] = {}
        self.order = {name: index for index, name in enumerate(characters)}

    def ease(self, key: tuple, target: float, speed: float = 0.28) -> float:
        value = self.smoothed.get(key, target)
        value += (target - value) * speed
        self.smoothed[key] = value
        return value

    def position(self, name: str, t: float) -> tuple[float, float]:
        """Где стоит персонаж и фаза шагов (0 — стоит)."""
        home = PLACES[self.cast[name]]
        x, walk = float(home), 0.0
        entering = self.outside[name]
        if entering:
            x = -260.0 if entering["from"] == "left" else WIDTH + 260.0
        for step in self.steps:
            if step["do"] not in ("enter", "exit") or name not in _names(step, self.cast) or t < step["start"]:
                continue
            k = min(1.0, (t - step["start"]) / step["length"])
            if step["do"] == "enter":
                edge = -260.0 if step["from"] == "left" else WIDTH + 260.0
                x = _mix(edge, home, k)
            else:
                x = _mix(home, -260.0 if step["to"] == "left" else WIDTH + 260.0, k)
            walk = (t - step["start"]) * 11 + 0.01 if k < 1 else 0.0
        return x, walk

    def prop_state(self, kind: str, t: float, positions: dict) -> tuple[float, float, float, list[str]]:
        """Центр предмета, его масштаб и кто держит."""
        prop = self.scene["props"][kind]

        def held(holders: list[str]) -> tuple[float, float, float]:
            if len(holders) == 2:
                a, b = (positions[name] for name in holders)
                return (a + b) / 2, 1235.0, min(1.0, abs(a - b) / 596)
            x = positions[holders[0]]
            return x - self.side(holders[0]) * 185, 1215.0, 0.52

        def resting() -> tuple[float, float, float]:
            busy = prop["at"] in self.cast.values()
            return float(PLACES[prop["at"]]), 1640.0 if busy else 1420.0, 0.6

        holders = prop["holders"]
        state = held(holders) if holders else resting()
        for step in self.steps:
            if step["do"] == "take" and step["item"] == kind and t >= step["start"]:
                k = _smooth(t, step["start"], step["length"] * 0.8)
                new = held([step["who"]])
                state = tuple(_mix(a, b, k) for a, b in zip(state, new))
                holders = [step["who"]] if k > 0.5 else holders
        return (*state, holders)

    def side(self, name: str) -> int:
        return -1 if PLACES[self.cast[name]] <= 540 else 1

    def focus(self, target: str, positions: dict, t: float) -> tuple[float, float]:
        if target in self.cast:
            return positions[target], 900.0
        x, y, _, _ = self.prop_state(target, t, positions)
        return x, y

    def camera(self, t: float, positions: dict) -> tuple[float, float, float]:
        start = self.info["start"]
        view = (_mix(1.06, 1.0, _smooth(t, start, 1.2)), HOME[0], HOME[1])
        for step in self.steps:
            if step["do"] != "zoom" or t < step["start"]:
                continue
            if step["to"] == "none":
                goal = (1.0, *HOME)
            else:
                x, y = self.focus(step["to"], positions, step["start"])
                zoom = 1.6 if step["to"] in self.cast else 1.9
                half = WIDTH / 2 / zoom
                goal = (zoom, min(max(x, half), WIDTH - half), y - (0 if step["to"] in self.cast else 85))
            k = _smooth(t, step["start"], step["length"])
            view = tuple(_mix(a, b, k) for a, b in zip(view, goal))
        return view

    def draw(self, events: list, number: int):
        t = number / FPS
        positions, walks = {}, {}
        for name in self.cast:
            positions[name], walks[name] = self.position(name, t)
        zoom, cx, cy = self.camera(t, positions)
        f = Frame(events, number, zoom, (cx, cy))
        art.BACKGROUNDS[self.scene["background"]](f, t)

        # что сейчас происходит
        talk = next((s for s in self.steps if s["do"] == "say" and s["start"] <= t < s["start"] + s["length"]), None)
        speaker = talk["who"] if talk and talk["who"] != NARRATOR else None
        mood = dict.fromkeys(self.cast, 0.0)
        gaze: dict[str, str] = {}
        jumps = dict.fromkeys(self.cast, 0.0)
        shock = dict.fromkeys(self.cast, 0.0)
        waving = set()
        banner = None
        for step in self.steps:
            if t < step["start"]:
                break
            progress = (t - step["start"]) / step["length"]
            action = step["do"]
            if action == "say":
                gaze = {}  # новая реплика отменяет прежние взгляды
                if "look" in step and step["who"] != NARRATOR:
                    gaze[step["who"]] = step["look"]
            elif action == "banner":
                banner = step
            elif action not in ("wait", "zoom"):
                for name in _names(step, self.cast):
                    if action == "mood":
                        mood[name] = MOODS[step["mood"]]
                    elif action == "look":
                        gaze[name] = step["to"]
                    elif action == "take":
                        gaze[name] = step["item"]
                    elif progress < 1:
                        if action == "jump":
                            jumps[name] = 130 * math.sin(math.pi * progress)
                        elif action == "surprise":
                            shock[name] = 1.0
                            jumps[name] = 24 * math.sin(math.pi * min(1.0, progress * 2))
                        elif action == "wave":
                            waving.add(name)

        poses = {}
        for name in self.cast:
            x = positions[name]
            target = gaze.get(name)
            if target is None and speaker:
                others = [other for other in self.cast if other != name]
                if name != speaker:
                    target = speaker
                elif others:
                    target = min(others, key=lambda other: abs(positions[other] - x))
            if target in (None, "viewer", name):
                look_x, look_y = 0.0, 0.1
            else:
                tx, ty = self.focus(target, positions, t)
                look_x, look_y = max(-1.0, min(1.0, (tx - x) / 250)), max(-0.4, min(1.0, (ty - 900) / 350))
            level = 0.0
            if name == speaker:
                index = int((t - talk["start"]) * FPS)
                if 0 <= index < len(talk["levels"]):
                    level = float(talk["levels"][index])
            seed = self.order[name] * 1.3
            blink = max(0.0, 1 - abs(((t + seed) % 3.1) - 2.9) / 0.1)
            surprised = self.ease((name, "shock"), shock[name], 0.4)
            lean = self.ease((name, "lean"), look_x * 14 if name == speaker else -look_x * 6 * surprised, 0.2)
            poses[name] = {
                "look": (self.ease((name, "lx"), look_x), self.ease((name, "ly"), look_y)),
                "mouth": max(level, 0.45 if shock[name] else 0.0),
                "brow": self.ease((name, "brow"), 1.3 if shock[name] else (0.7 if name == speaker else 0.2)),
                "smile": self.ease((name, "smile"), 1.0 if target == "viewer" or mood[name] > 0 else 0.45),
                "mood": self.ease((name, "mood"), mood[name]),
                "blink": 0.0 if shock[name] else blink,
                "lean": lean,
                "jump": jumps[name],
                "bob": 6 * math.sin(t * 2.4 + seed * 2) - 20 * level + (8 * abs(math.sin(walks[name])) if walks[name] else 0),
            }

        # персонажи
        anchors, transforms = {}, {}
        for name in self.cast:
            info, pose, x = self.characters[name], poses[name], positions[name]
            f.shape(ellipse(x, art.FLOOR + 20, 150 - pose["jump"] * 0.4, 26), "000000", alpha=0xB0, blur=6)

            def move(point, pose=pose):  # наклон вокруг ног, подпрыгивание и покачивание
                px, py = point
                return (px + pose["lean"] * (art.FLOOR - py) / 900,
                        py - pose["jump"] + pose["bob"] * min(1.0, max(0.0, (art.FLOOR - 25 - py) / 500)))

            transforms[name] = f.transform = move
            anchors[name] = art.CHARACTERS[info["kind"]](f, x, self.side(name), info["color"], walks[name])
            art.face(f, anchors[name], pose)
            f.transform = None

        # предметы, потом руки поверх них
        hands: dict[str, dict[int, tuple[float, float]]] = {name: {} for name in self.cast}
        for kind, prop in self.scene["props"].items():
            x, y, size, holders = self.prop_state(kind, t, positions)
            bob = 7 * math.sin(t * 2.4) if holders else 0.0
            if holders:
                y += bob - sum(poses[name]["jump"] for name in holders) / len(holders)
            else:
                f.shape(ellipse(x, y + 165 * size + 8, 230 * size, 26 * size), "000000", alpha=0xB0, blur=6)
            f.transform = lambda p, x=x, y=y, size=size: (x + (p[0] - x) * size, y + (p[1] - y) * size)
            f.unit = size
            art.PROPS[kind](f, x, y, prop["label"], prop["color"])
            f.transform, f.unit = None, 1.0
            reach = (208 if kind == "parcel" else 165) * size
            if len(holders) == 2:
                for name, direction in zip(sorted(holders, key=positions.get), (1, -1)):
                    hands[name][direction] = (x - direction * reach, y + 62 * size)
            elif holders:
                hands[holders[0]][-self.side(holders[0])] = (x + self.side(holders[0]) * 35 * size, y + 175 * size)

        for name in self.cast:
            a, x, pose = anchors[name], positions[name], poses[name]
            for direction in (-1, 1):
                held = hands[name].get(direction)
                body_y = pose["bob"] - pose["jump"]
                start = art.Anchors(**{**a.__dict__, "shoulder_y": a.shoulder_y + body_y})
                if held:
                    art.arm(f, start, x + pose["lean"] * 0.45, self.side(name), direction, held)
                    continue
                raised = name in waving and direction == -self.side(name)
                if raised:
                    hand = (x + direction * (a.shoulder + 150) + 35 * math.sin(t * 14), a.shoulder_y - 190 + body_y)
                elif pose["mood"] < -0.5:
                    hand = (x + direction * (a.shoulder + 90), a.shoulder_y + 190 + body_y)
                else:
                    swing = 30 * math.sin(walks[name]) * direction if walks[name] else 0.0
                    hand = (x + direction * (a.shoulder + 130) + swing, a.shoulder_y + 120 + body_y)
                art.arm(f, start, x + pose["lean"] * 0.45, self.side(name), direction, hand, raised)

        # субтитры и плашка
        if self.subtitles and talk and zoom < 1.15:
            spoken = t - talk["start"]
            part = [text for begin, text in talk["captions"] if begin <= spoken] or [talk["captions"][0][1]]
            index = -1 if talk["who"] == NARRATOR else self.order[talk["who"]]
            fill = "BFE3FF" if index < 0 else ("FFFFFF", "FFE066", "B6F28C", "FFC2DC")[index % 4]
            f.text(part[-1], WIDTH / 2, 1760, 62, fill, 5, "3A2410")
        if banner:
            k = _smooth(t, banner["start"], 0.35)
            pop = 100 * (0.7 + 0.3 * k + 0.08 * math.sin(math.pi * k))
            alpha = int(255 * (1 - k))
            lines = banner["lines"]
            bottom = 245 + 70 + 110 * len(lines)
            f.shape(rect(45, 245, WIDTH - 45, bottom), "FFC200", 12, "3A2410", alpha=alpha, screen=True)
            for index, line in enumerate(lines):
                size = min(84, int(1700 / max(len(line), 1)))
                f.text(line, WIDTH / 2, 335 + index * 110, size, "1B1B1B", scale=pop, alpha=alpha)


# ---------- сборка ----------

def produce(script: dict, output: Path, job_dir: Path, rate: str = "+6%", yo: bool = True) -> Path:
    job_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    print("Озвучиваю реплики…")
    plan, sounds = _schedule_with_backup(script["scenes"], script["characters"], rate, yo)
    count = round(plan[-1][0]["end"] * FPS)

    print(f"Рисую {count} кадров…")
    events: list[str] = []
    for scene, (info, *steps) in zip(script["scenes"], plan):
        state = Scene(scene, info, steps, script["characters"], script["subtitles"])
        for number in range(round(info["start"] * FPS), round(info["end"] * FPS)):
            state.draw(events, number)
            if script["ad"]:
                Frame(events, number, 1.0, (WIDTH / 2, HEIGHT / 2)).text("Реклама", 130, 110, 46, "FFFFFF", 4, "000000")
    (job_dir / "cartoon.ass").write_text(HEADER + "\n".join(events) + "\n", encoding="utf-8-sig")

    inputs, chains, labels = [], [], []
    for index, (path, start) in enumerate(sounds, 1):
        shutil.copyfile(path, job_dir / f"voice{index}{path.suffix}")
        inputs += ["-i", f"voice{index}{path.suffix}"]
        chains.append(f"[{index}:a]aresample=48000,adelay={round(start * 1000)}:all=1[a{index}]")
        labels.append(f"[a{index}]")
    duration = count / FPS
    if labels:
        chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,apad,alimiter=limit=0.95[a]")
    else:
        chains.append("anullsrc=r=48000:cl=stereo[a]")
    chains.append(f"[0:v]ass=cartoon.ass,scale={WIDTH}:{HEIGHT}:flags=lanczos,format=yuv420p[v]")
    run_ffmpeg(
        ["-f", "lavfi", "-i", # рисуем в 720×1280 и увеличиваем: так вдвое быстрее, а на телефоне разницы почти нет
         f"color=c=black:s={WIDTH * 2 // 3}x{HEIGHT * 2 // 3}:r={FPS}", *inputs,
         "-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]", "-t", f"{duration:.2f}",
         "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(output.resolve())],
        duration, "Мультик", cwd=job_dir,
    )
    return output
