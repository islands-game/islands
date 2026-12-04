"""Проба мультика: два банана и посылка BRING.

Всё рисуется кодом как векторные фигуры в субтитрах ASS (их рисует FFmpeg), без новых библиотек.
Запуск из папки shorts-maker:  python cartoons/banan_bring.py
"""
from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys
from pathlib import Path

import edge_tts
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ffmpeg_utils import find_ffmpeg  # noqa: E402

WIDTH, HEIGHT, FPS = 1080, 1920, 25
WORK = ROOT / "temp" / "multik"
OUTPUT = ROOT / "output" / "multik_banan_bring.mp4"

LINES = [  # кто, голос, скорость, высота, во сколько раз поднять тон после, текст
    (0, "ru-RU-DmitryNeural", "+8%", "+0Hz", 1.2, "Я банан, ты банан… Тогда почему у нас родилась посылка?!"),
    (1, "ru-RU-SvetlanaNeural", "+5%", "+8Hz", 1.0, "Да потому что нам нужно отправить посылку!"),
]
SLOGAN = ("BRING — доставляем", "даже банановые истории!")


# ---------- голос ----------

async def _speak(text: str, voice: str, rate: str, pitch: str, path: Path) -> list[tuple[float, float, str]]:
    words = []
    talk = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    with path.open("wb") as audio:
        async for chunk in talk.stream():
            if chunk["type"] == "audio":
                audio.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append((start, start + chunk["duration"] / 1e7, chunk["text"]))
    return words


def speak(text, voice, rate, pitch, path):
    memo, key = path.with_suffix(".json"), [text, voice, rate, pitch]
    if memo.is_file() and path.is_file():
        saved = json.loads(memo.read_text(encoding="utf-8"))
        if saved["key"] == key:
            return saved["words"]
    for attempt in range(8):  # сервис голосов иногда молчит
        try:
            words = asyncio.run(asyncio.wait_for(_speak(text, voice, rate, pitch, path), 30))
            if words:
                memo.write_text(json.dumps({"key": key, "words": words}, ensure_ascii=False), encoding="utf-8")
                return words
        except Exception as error:  # noqa: BLE001
            print(f"голос не ответил ({type(error).__name__}), попытка {attempt + 2}")
    raise SystemExit("Голос так и не ответил. Запусти ещё раз позже.")


def loudness(path: Path) -> np.ndarray:
    """Громкость по кадрам от 0 до 1 — по ней открывается рот."""
    raw = subprocess.run([find_ffmpeg(), "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    sound = np.frombuffer(raw, dtype=np.int16).astype(float)
    step = 16000 // FPS
    levels = np.array([np.sqrt(np.mean(sound[i:i + step] ** 2)) for i in range(0, len(sound) - step, step)])
    return np.clip(levels / (np.percentile(levels, 92) + 1), 0, 1)


def raise_tone(path: Path, factor: float) -> Path:
    """Мультяшный голос: выше тон, длина та же. Мужской голос сервиса настройку высоты не принимает."""
    if factor == 1.0:
        return path
    target = path.with_suffix(".wav")
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-i", str(path), "-af",
                    f"aresample=48000,asetrate={round(48000 * factor)},aresample=48000,atempo={1 / factor:.5f}",
                    str(target)], check=True)
    return target


# ---------- рисование ----------

def color(rgb: str) -> str:
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def ellipse(cx, cy, rx, ry, count=28):
    return [(cx + rx * math.cos(2 * math.pi * i / count), cy + ry * math.sin(2 * math.pi * i / count))
            for i in range(count)]


def stroke(points, width):
    """Толстая линия по точкам → многоугольник. width — число или список по точкам."""
    widths = width if isinstance(width, list) else [width] * len(points)
    left, right = [], []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
        length = math.hypot(bx - ax, by - ay) or 1
        nx, ny = -(by - ay) / length * widths[i] / 2, (bx - ax) / length * widths[i] / 2
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return left + right[::-1]


def bezier(p0, p1, p2, p3, count=24):
    result = []
    for i in range(count + 1):
        t = i / count
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        result.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return result


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class Frame:
    def __init__(self, events: list, number: int, zoom: float, center: tuple[float, float]):
        self.events, self.zoom, self.center, self.layer = events, zoom, center, 0
        self.time = f"{_clock(number / FPS)},{_clock((number + 1) / FPS)}"

    def camera(self, point):
        return (WIDTH / 2 + (point[0] - self.center[0]) * self.zoom,
                HEIGHT / 2 + (point[1] - self.center[1]) * self.zoom)

    def shape(self, points, fill, outline=0.0, line="3A2410", alpha=0, screen=False, blur=0.0):
        if not screen:
            points = [self.camera(p) for p in points]
            outline *= self.zoom
        path = "m {:.0f} {:.0f} l ".format(*points[0]) + " ".join(f"{x:.0f} {y:.0f}" for x, y in points[1:])
        # {\p1} рисует вектор; координаты экранные
        tags = (f"\\an7\\pos(0,0)\\1c{color(fill)}\\3c{color(line)}\\bord{outline:.1f}\\shad0"
                f"\\1a&H{alpha:02X}&\\be{int(blur)}\\p1")
        self.layer += 1
        self.events.append(f"Dialogue: {self.layer},{self.time},D,,0,0,0,,{{{tags}}}{path}")

    def text(self, value, x, y, size, fill, outline=0.0, line="000000", scale=100.0, alpha=0):
        self.layer += 1
        tags = (f"\\an5\\pos({x:.0f},{y:.0f})\\fs{size}\\1c{color(fill)}\\3c{color(line)}\\bord{outline}\\shad0"
                f"\\fscx{scale:.0f}\\fscy{scale:.0f}\\1a&H{alpha:02X}&\\3a&H{alpha:02X}&")
        self.events.append(f"Dialogue: {self.layer},{self.time},T,,0,0,0,,{{{tags}}}{value}")


def _clock(seconds: float) -> str:
    cents = round(seconds * 100)
    return f"{cents // 360000}:{cents // 6000 % 60:02}:{cents // 100 % 60:02}.{cents % 100:02}"


def background(f: Frame):
    f.shape(rect(-600, -600, 1700, 1480), "7FD0E8")
    for i, band in enumerate(("8DD7EC", "9CDEEF", "ADE5F2")):  # мягкий «градиент»
        f.shape(rect(-600, 520 + i * 260, 1700, 1480), band)
    # окно с облаками
    f.shape(rect(300, 190, 780, 620), "FFFFFF", 14, "C98B4E")
    f.shape(rect(318, 208, 762, 602), "BDEBFF")
    for cx, cy in ((420, 330), (650, 460)):
        for dx, dy, r in ((-45, 10, 36), (0, -8, 52), (50, 12, 38)):
            f.shape(ellipse(cx + dx, cy + dy, r, r * 0.8), "FFFFFF")
    f.shape(rect(532, 200, 548, 610), "C98B4E")
    f.shape(rect(310, 398, 770, 414), "C98B4E")
    # пол
    f.shape(rect(-600, 1480, 1700, 2500), "E8A867", 6, "B8773F")
    for y in (1580, 1700, 1840):
        f.shape(rect(-600, y, 1700, y + 6), "D2904F")


def parcel(f: Frame, cx, cy):
    f.shape(ellipse(cx, 1560, 230, 30), "000000", alpha=0xB0, blur=6)
    f.shape([(cx - 195, cy - 135), (cx - 150, cy - 190), (cx + 240, cy - 190), (cx + 195, cy - 135)], "E6B574", 8)
    f.shape([(cx + 195, cy - 135), (cx + 240, cy - 190), (cx + 240, cy + 110), (cx + 195, cy + 165)], "A8713C", 8)
    f.shape(rect(cx - 195, cy - 135, cx + 195, cy + 165), "CC9457", 8)
    f.shape([(cx - 30, cy - 135), (cx + 15, cy - 190), (cx + 75, cy - 190), (cx + 30, cy - 135)], "F2D49B")
    f.shape(rect(cx - 30, cy - 135, cx + 30, cy - 78), "F2D49B")
    f.shape(rect(cx - 170, cy - 65, cx + 170, cy + 80), "FFFFFF", 6)
    x, y = f.camera((cx, cy + 9))
    f.text("BRING", x, y, 104, "1B1B1B", scale=100 * f.zoom)
    f.shape(rect(cx - 150, cy + 112, cx - 60, cy + 126), "7A4E24")
    f.shape(rect(cx - 150, cy + 136, cx - 90, cy + 148), "7A4E24")


def banana(f: Frame, x, y, side, pose):
    """side: -1 левый, +1 правый. pose: bob, lean, mouth, look, brow, blink, smile."""
    bob, lean = pose["bob"], pose["lean"]

    def move(point):  # наклон вокруг ног + подпрыгивание
        px, py = point
        return px + lean * (1520 - py) / 900, py + bob * min(1.0, (1520 - py) / 500)

    def shape(points, *args, **kw):
        f.shape([move(p) for p in points], *args, **kw)

    f.shape(ellipse(x, 1565, 150, 26), "000000", alpha=0xB0, blur=6)
    # ноги и ботинки
    for foot in (-55, 55):
        shape(stroke([(x + foot * 0.7, 1370), (x + foot, 1535)], 30), "E8B400", 7)
        f.shape(ellipse(x + foot + side * -10, 1545, 58, 30), "E8503A", 7)
    # тело: изгиб наружу
    spine = bezier((x - side * 25, 640), (x + side * 130, 800), (x + side * 120, 1180), (x - side * 15, 1425), 30)
    widths = [max(46.0, 256 * math.sin(math.pi * (0.07 + 0.86 * i / 30)) ** 0.7) for i in range(31)]
    shape(stroke(spine, widths), "FFD92E", 10)
    inner = [(px + side * w * 0.27, py) for (px, py), w in zip(spine, widths)]
    shape(stroke(inner[3:-3], [w * 0.2 for w in widths[3:-3]]), "F2BE00")
    shine = [(px - side * w * 0.3, py) for (px, py), w in zip(spine, widths)]
    shape(stroke(shine[6:16], 22), "FFF08A")
    top = spine[0]
    shape([(top[0] - 24, top[1] + 8), (top[0] - 20 - side * 14, top[1] - 62), (top[0] + 14 - side * 14, top[1] - 68),
           (top[0] + 24, top[1] + 8)], "8A6A1E", 8)
    shape(ellipse(spine[-1][0], spine[-1][1] + 8, 28, 20), "6B4A14", 5)

    # лицо
    fx = x + side * 62
    look_x, look_y = pose["look"]
    for eye in (-52, 52):
        ex, ey = fx + eye, 860
        height = 56 * (1 - pose["blink"]) + 4
        shape(ellipse(ex, ey, 47, height), "FFFFFF", 7)
        if pose["blink"] < 0.6:
            shape(ellipse(ex + look_x * 17, ey + look_y * 16, 22, min(24, height - 6)), "2A1A0A")
            shape(ellipse(ex + look_x * 17 - 7, ey + look_y * 16 - 8, 7, 7), "FFFFFF")
        brow = ey - 82 - pose["brow"] * 30
        tilt = pose["brow"] * 14 * (1 if eye < 0 else -1)
        shape(stroke(bezier((ex - 40, brow + tilt), (ex - 12, brow - 18), (ex + 12, brow - 18),
                            (ex + 40, brow - tilt), 10), 17), "6B4A14")
    for cheek in (-100, 100):
        shape(ellipse(fx + cheek, 955, 28, 17), "FF8C5A", alpha=0x60, blur=3)

    mouth_y = 985
    if pose["mouth"] > 0.12:
        open_h = 10 + 52 * pose["mouth"]
        width = 56 - 14 * pose["mouth"]
        half = [(fx + width * math.cos(a), mouth_y + open_h * math.sin(a)) for a in np.linspace(0, math.pi, 18)]
        shape(half + [(fx - width * 0.5, mouth_y - 12), (fx + width * 0.5, mouth_y - 12)], "7A1F1F", 7)
        if open_h > 24:
            shape(ellipse(fx, mouth_y + open_h * 0.68, width * 0.5, open_h * 0.24), "FF6F7D")
        shape(rect(fx - width * 0.55, mouth_y - 9, fx + width * 0.55, mouth_y + 4), "FFFFFF")
    else:
        curve = 22 + 30 * pose["smile"]
        wide = 42 + 24 * pose["smile"]
        shape(stroke(bezier((fx - wide, mouth_y - 6), (fx - 22, mouth_y + curve), (fx + 22, mouth_y + curve),
                            (fx + wide, mouth_y - 6), 14), 13), "6B1F1F")


def arms(f: Frame, x, side, pose, box):
    """Руки рисуются после коробки, чтобы ладони были поверх неё."""
    bx, by = box
    shoulder = (x - side * 20 + pose["lean"] * 0.45, 1120 + pose["bob"])
    hand = (bx + side * 208, by + 62)
    elbow = ((shoulder[0] + hand[0]) / 2 + side * 10, max(shoulder[1], hand[1]) + 85)
    path = bezier(shoulder, elbow, elbow, hand, 18)
    f.shape(stroke(path, 34), "E8B400", 8)
    f.shape(ellipse(hand[0], hand[1], 36, 42), "FFD92E", 8)
    far = (x + side * 120 + pose["lean"] * 0.4, 1160 + pose["bob"])
    wave = (x + side * 190, 1245 + pose["bob"] - 30 * pose["smile"])
    f.shape(stroke(bezier(far, (far[0] + side * 70, far[1]), (wave[0], wave[1] - 50), wave, 14), 32), "E8B400", 8)
    f.shape(ellipse(wave[0], wave[1], 33, 36), "FFD92E", 8)


# ---------- сценарий ----------

def smooth(t: float, start: float, length: float) -> float:
    value = min(1.0, max(0.0, (t - start) / length))
    return value * value * (3 - 2 * value)


def mix(a, b, k):
    return a + (b - a) * k


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    voices, starts, ends = [], [], []
    clock = 0.5
    for number, (who, voice, rate, pitch, factor, line) in enumerate(LINES):
        path = WORK / f"line{number}.mp3"
        words = speak(line, voice, rate, pitch, path)
        path = raise_tone(path, factor)
        voices.append({"path": path, "who": who, "words": words, "levels": loudness(path)})
        starts.append(clock)
        ends.append(clock + words[-1][1])
        clock = ends[-1] + 0.45

    surprise = ends[1] + 0.1          # первый удивлённо смотрит на второго
    to_viewer = surprise + 0.9        # оба к зрителю
    zoom_start = to_viewer + 1.0
    slogan_at = zoom_start + 0.7
    total = max(11.0, slogan_at + 2.8)
    count = round(total * FPS)

    events: list[str] = []
    for number in range(count):
        t = number / FPS
        z = smooth(t, zoom_start, 1.3)
        intro = 1.06 - 0.06 * smooth(t, 0, 1.2)
        f = Frame(events, number, mix(intro, 2.05, z), (540, mix(960, 1150, z)))
        background(f)

        mouth = [0.0, 0.0]
        talking = None
        for voice, start in zip(voices, starts):
            index = int((t - start) * FPS)
            if 0 <= index < len(voice["levels"]):
                mouth[voice["who"]] = float(voice["levels"][index])
                talking = voice["who"]

        viewer = smooth(t, to_viewer, 0.35)
        poses = []
        for who, side in ((0, -1), (1, 1)):
            blink = max(0.0, 1 - abs(((t + who * 1.3) % 3.1) - 2.9) / 0.1)
            bob = 6 * math.sin(t * 2.4 + who * 2) - (22 * mouth[who] if talking == who else 0)
            if who == 0:
                asking = smooth(t, starts[0] + 1.6, 0.4) * (1 - smooth(t, ends[0] + 0.3, 0.4))
                shock = smooth(t, surprise, 0.2) * (1 - viewer)
                # сначала смотрит на посылку, потом на соседа, потом на нас
                partner = max(smooth(t, starts[0] + 1.7, 0.3), shock)
                look = (mix(mix(0.8, 1.0, partner), 0, viewer), mix(mix(0.9, 0.0, partner), 0.1, viewer))
                brow = max(0.35, asking, shock * 1.3) * (1 - viewer * 0.6)
                lean = mix(-10 * shock + 14 * asking * (1 - shock), 0, viewer)
                smile = viewer
                if shock > 0.5:
                    mouth[0] = max(mouth[0], 0.45)  # рот «о»
                    bob -= 18 * math.sin(math.pi * smooth(t, surprise, 0.45))
            else:
                answering = smooth(t, starts[1] - 0.2, 0.4)
                look = (mix(mix(-0.8, -1.0, answering), 0, viewer), mix(mix(0.8, 0.0, answering), 0.1, viewer))
                brow = 0.15
                lean = mix(-14 * answering, 0, viewer)
                smile = 0.5 + 0.5 * viewer
            poses.append({"bob": bob, "lean": lean * (1 if who == 0 else 1), "mouth": mouth[who], "look": look,
                          "brow": brow, "blink": blink, "smile": smile})

        box = (540, 1235 + 7 * math.sin(t * 2.4))
        banana(f, 242, 0, -1, poses[0])
        banana(f, 838, 0, 1, poses[1])
        parcel(f, *box)
        arms(f, 242, -1, poses[0], box)
        arms(f, 838, 1, poses[1], box)

        # субтитры реплик
        if z < 0.05:
            for index, (voice, start, end) in enumerate(zip(voices, starts, ends)):
                if start <= t < end + 0.3:
                    words = LINES[index][5].split()
                    half = len(words) // 2 + 1
                    chunks = [words[:half], words[half:]]
                    spoken = voice["words"]
                    border = start + spoken[min(half, len(spoken) - 1)][0]
                    part = chunks[1] if t >= border and chunks[1] else chunks[0]
                    f.text(" ".join(part), WIDTH / 2, 1740, 62, "FFFFFF" if index == 0 else "FFE066", 5, "3A2410")

        appear = smooth(t, slogan_at, 0.35)
        if appear > 0:
            pop = 100 * (0.7 + 0.3 * appear + 0.08 * math.sin(math.pi * appear))
            alpha = int(255 * (1 - appear))
            f.shape(rect(45, 245, 1035, 535), "FFC200", 12, "3A2410", alpha=alpha, screen=True)
            f.text(SLOGAN[0], WIDTH / 2, 335, 84, "1B1B1B", scale=pop, alpha=alpha)
            f.text(SLOGAN[1], WIDTH / 2, 445, 70, "1B1B1B", scale=pop, alpha=alpha)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: D,Arial,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: T,Arial,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    (WORK / "cartoon.ass").write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")

    inputs, chains, labels = [], [], []
    for index, (voice, start) in enumerate(zip(voices, starts), 1):
        inputs += ["-i", str(voice["path"])]
        delay = round(start * 1000)
        chains.append(f"[{index}:a]aresample=48000,adelay={delay}:all=1[a{index}]")
        labels.append(f"[a{index}]")
    graph = ";".join(chains + [f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,apad,alimiter=limit=0.95[a]",
                               "[0:v]ass=cartoon.ass,format=yuv420p[v]"])
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}", *inputs, "-filter_complex", graph,
                    "-map", "[v]", "-map", "[a]", "-t", f"{count / FPS:.2f}", "-c:v", "libx264", "-crf", "19",
                    "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(OUTPUT)],
                   check=True, cwd=WORK)

    stills = {"start": 0.2, "ask": starts[0] + 2.2, "answer": starts[1] + 1.0, "shock": surprise + 0.5,
              "viewer": to_viewer + 0.7, "end": total - 0.2}
    for name, second in stills.items():
        subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{second:.2f}", "-i", str(OUTPUT),
                        "-frames:v", "1", "-vf", "scale=360:-1", str(WORK / f"{name}.png")], check=True)
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error",
                    *[arg for name in stills for arg in ("-i", str(WORK / f"{name}.png"))],
                    "-filter_complex", "[0][1][2]hstack=3[a];[3][4][5]hstack=3[b];[a][b]vstack", str(WORK / "sheet.png")],
                   check=True)
    print(f"Готово: {OUTPUT}  ({count / FPS:.1f} с)")


if __name__ == "__main__":
    main()
