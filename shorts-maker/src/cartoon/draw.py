"""Рисование: каждая фигура — строка в субтитрах ASS, их растеризует FFmpeg (libass)."""
from __future__ import annotations

import math

WIDTH, HEIGHT, FPS = 1080, 1920, 25  # 25 к/с: кадр ровно 4 сотых секунды, как в таймкодах ASS
HOME = (540.0, 960.0)  # центр камеры по умолчанию


def color(rgb: str) -> str:
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def ellipse(cx, cy, rx, ry, count=28):
    return [(cx + rx * math.cos(2 * math.pi * i / count), cy + ry * math.sin(2 * math.pi * i / count))
            for i in range(count)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bezier(p0, p1, p2, p3, count=24):
    result = []
    for i in range(count + 1):
        t = i / count
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        result.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return result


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


def safe_text(value: str) -> str:
    """Чужой текст не должен стать командой ASS."""
    return " ".join(value.replace("\\", "/").replace("{", "(").replace("}", ")").split())


def _clock(seconds: float) -> str:
    cents = round(seconds * 100)
    return f"{cents // 360000}:{cents // 6000 % 60:02}:{cents // 100 % 60:02}.{cents % 100:02}"


class Frame:
    """Один кадр. transform — сдвиг/наклон персонажа в мире; камера — zoom и center."""

    def __init__(self, events: list, number: int, zoom: float, center: tuple[float, float]):
        self.events, self.zoom, self.center, self.layer = events, zoom, center, 0
        self.time = f"{_clock(number / FPS)},{_clock((number + 1) / FPS)}"
        self.transform = None
        self.unit = 1.0  # масштаб рамок и текста внутри уменьшенного предмета

    def camera(self, point):
        return (WIDTH / 2 + (point[0] - self.center[0]) * self.zoom,
                HEIGHT / 2 + (point[1] - self.center[1]) * self.zoom)

    def shape(self, points, fill, outline=0.0, line="3A2410", alpha=0, screen=False, blur=0):
        if not screen:
            if self.transform:
                points = [self.transform(p) for p in points]
            points = [self.camera(p) for p in points]
            outline *= self.zoom * self.unit
        path = "m {:.0f} {:.0f} l ".format(*points[0]) + " ".join(f"{x:.0f} {y:.0f}" for x, y in points[1:])
        tags = (f"\\an7\\pos(0,0)\\1c{color(fill)}\\3c{color(line)}\\bord{outline:.1f}\\shad0"
                f"\\1a&H{alpha:02X}&\\be{int(blur)}\\p1")
        self.layer += 1
        self.events.append(f"Dialogue: {self.layer},{self.time},D,,0,0,0,,{{{tags}}}{path}")

    def text(self, value, x, y, size, fill, outline=0.0, line="000000", scale=100.0, alpha=0, screen=True):
        if not screen:
            if self.transform:
                x, y = self.transform((x, y))
            x, y = self.camera((x, y))
            scale *= self.zoom * self.unit
        self.layer += 1
        tags = (f"\\an5\\pos({x:.0f},{y:.0f})\\fs{size}\\1c{color(fill)}\\3c{color(line)}\\bord{outline}\\shad0"
                f"\\fscx{scale:.0f}\\fscy{scale:.0f}\\1a&H{alpha:02X}&\\3a&H{alpha:02X}&")
        self.events.append(f"Dialogue: {self.layer},{self.time},T,,0,0,0,,{{{tags}}}{safe_text(value)}")


HEADER = f"""[Script Info]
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
