"""Набор рисунков: персонажи, фоны, предметы.

Новый персонаж — функция в CHARACTERS: рисует тело и возвращает Anchors (где лицо и руки).
Новый фон — функция в BACKGROUNDS, новый предмет — в PROPS. Всё из простых фигур.
Земля (подошвы) на высоте FLOOR, ширина персонажа около 300.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from src.cartoon.draw import Frame, bezier, ellipse, rect, stroke

FLOOR = 1545
COLORS = {"red": "E8503A", "blue": "3E7BE0", "green": "4BAE5B", "orange": "F59A3C", "purple": "8E63C9",
          "gray": "9AA3AE", "pink": "F28AB2", "yellow": "FFD92E"}


@dataclass
class Anchors:
    face_x: float
    eye_y: float
    eye_gap: float
    eye_r: float
    mouth_y: float
    mouth_size: float
    shoulder_y: float
    shoulder: float  # расстояние плеча от середины
    arm_color: str
    hand_color: str
    brow_color: str


def _legs(f: Frame, x, side, color, shoe, top, walk, width=30):
    for index, foot in enumerate((-55, 55)):
        lift = max(0.0, math.sin(walk + index * math.pi)) * 30 if walk else 0.0
        f.shape(stroke([(x + foot * 0.7, top), (x + foot, FLOOR - 10 - lift)], width), color, 7)
        f.shape(ellipse(x + foot - side * 10, FLOOR - lift, 58, 30), shoe, 7)


def banana(f: Frame, x, side, color, walk) -> Anchors:
    body = color or "FFD92E"
    _legs(f, x, side, "E8B400", "E8503A", 1370, walk)
    spine = bezier((x - side * 25, 640), (x + side * 130, 800), (x + side * 120, 1180), (x - side * 15, 1425), 30)
    widths = [max(46.0, 256 * math.sin(math.pi * (0.07 + 0.86 * i / 30)) ** 0.7) for i in range(31)]
    f.shape(stroke(spine, widths), body, 10)
    inner = [(px + side * w * 0.27, py) for (px, py), w in zip(spine, widths)]
    f.shape(stroke(inner[3:-3], [w * 0.2 for w in widths[3:-3]]), "F2BE00" if not color else body)
    shine = [(px - side * w * 0.3, py) for (px, py), w in zip(spine, widths)]
    f.shape(stroke(shine[6:16], 22), "FFF08A", alpha=0x30)
    top = spine[0]
    f.shape([(top[0] - 24, top[1] + 8), (top[0] - 20 - side * 14, top[1] - 62), (top[0] + 14 - side * 14, top[1] - 68),
             (top[0] + 24, top[1] + 8)], "8A6A1E", 8)
    f.shape(ellipse(spine[-1][0], spine[-1][1] + 8, 28, 20), "6B4A14", 5)
    return Anchors(x + side * 62, 860, 52, 47, 985, 1.0, 1120, 20, "E8B400", "FFD92E", "6B4A14")


def cat(f: Frame, x, side, color, walk) -> Anchors:
    fur = color or "F59A3C"
    tail = bezier((x + side * 80, 1360), (x + side * 230, 1400), (x + side * 240, 1180), (x + side * 150, 1090), 18)
    f.shape(stroke(tail, 52), fur, 8)
    _legs(f, x, side, fur, fur, 1330, walk, 54)
    f.shape(ellipse(x, 1225, 118, 190), fur, 10)
    f.shape(ellipse(x, 1265, 70, 125), "FFF1DC")
    for ear in (-1, 1):
        f.shape([(x + ear * 140, 835), (x + ear * 135, 670), (x + ear * 35, 765)], fur, 10)
        f.shape([(x + ear * 118, 795), (x + ear * 115, 715), (x + ear * 70, 760)], "F7A9B8")
    f.shape(ellipse(x, 900, 150, 135), fur, 10)
    for dx in (-34, 0, 34):
        f.shape(stroke([(x + dx, 772), (x + dx * 0.8, 815)], 14), "C46F1E")
    f.shape(ellipse(x, 962, 72, 50), "FFF1DC")
    f.shape([(x - 18, 935), (x + 18, 935), (x, 955)], "E8607A", 4)
    for ear in (-1, 1):
        for dy in (-8, 18):
            f.shape(stroke([(x + ear * 62, 960 + dy * 0.4), (x + ear * 168, 950 + dy)], 5), "3A2410")
    return Anchors(x, 865, 55, 36, 985, 0.62, 1160, 85, fur, fur, "8A4A12")


def person(f: Frame, x, side, color, walk) -> Anchors:
    shirt = color or "3E7BE0"
    skin, hair = "F4C29B", "5A3418"
    _legs(f, x, side, "35507A", "3A2A20", 1250, walk, 62)
    f.shape(ellipse(x, 825, 142, 150), hair, 9)
    f.shape([(x - 105, 975), (x + 105, 975), (x + 120, 1265), (x - 120, 1265)], shirt, 10)
    f.shape(rect(x - 30, 925, x + 30, 985), skin, 7)
    f.shape(ellipse(x, 850, 122, 128), skin, 9)
    fringe = bezier((x - 122, 828), (x - 105, 690), (x + 110, 690), (x + 124, 828), 20)
    f.shape(fringe + bezier((x + 124, 828), (x + 45, 758), (x - 20, 790), (x - 122, 828), 14)[1:-1], hair, 7)
    f.shape(ellipse(x, 888, 12, 9), "E0A57C")
    return Anchors(x, 845, 46, 32, 935, 0.7, 1030, 95, shirt, skin, hair)


# ---------- звери: одна фигура, разные уши, морды и хвосты ----------

ANIMALS = {  # цвет, светлые части, уши, хвост
    "dog": ("C98B4E", "F6E3C8", "floppy", "short"),
    "rabbit": ("DADFE8", "FFFFFF", "long", "puff"),
    "bear": ("9A6B45", "E3C29B", "round", "puff"),
    "fox": ("EF7A2F", "FFF6EA", "pointy", "bushy"),
    "mouse": ("AEB4BF", "F2F2F5", "big", "thin"),
    "pig": ("F7A9B8", "FCD3DC", "pointy", "thin"),
    "dragon": ("5BB86A", "F4E48A", "horns", "dragon"),
}


def _animal(kind: str):
    base, light, ears, tail = ANIMALS[kind]

    def draw(f: Frame, x, side, color, walk) -> Anchors:
        fur = color or base
        if tail in ("bushy", "dragon", "thin", "short"):
            reach = 140 if tail == "short" else 240
            curve = bezier((x + side * 80, 1360), (x + side * reach, 1400), (x + side * reach, 1220),
                           (x + side * (reach - 60), 1130 if tail != "short" else 1260), 18)
            thick = {"bushy": 100, "dragon": 70, "thin": 22, "short": 45}[tail]
            f.shape(stroke(curve, [thick * (1 - 0.5 * i / 18) + 6 for i in range(19)]), fur, 8)
            if tail == "bushy":
                f.shape(ellipse(*curve[-1], 34, 38), light)
        else:
            f.shape(ellipse(x + side * 118, 1340, 50, 50), light, 8)
        if kind == "dragon":
            for wing in (-1, 1):
                f.shape([(x + wing * 80, 1100), (x + wing * 245, 990), (x + wing * 215, 1110),
                         (x + wing * 240, 1170), (x + wing * 90, 1210)], "3F8F52", 9)
        _legs(f, x, side, fur, fur, 1330, walk, 58)
        f.shape(ellipse(x, 1225, 122, 190), fur, 10)
        f.shape(ellipse(x, 1265, 74, 125), light)
        for ear in (-1, 1):
            if ears == "long":
                f.shape(ellipse(x + ear * 68, 665, 42, 135), fur, 10)
                f.shape(ellipse(x + ear * 68, 670, 20, 100), "F7A9B8")
            elif ears in ("round", "big"):
                r = 62 if ears == "round" else 92
                f.shape(ellipse(x + ear * 112, 780, r, r), fur, 10)
                f.shape(ellipse(x + ear * 112, 780, r * 0.55, r * 0.55), "F7A9B8" if ears == "big" else light)
            elif ears == "pointy":
                f.shape([(x + ear * 140, 835), (x + ear * 140, 665), (x + ear * 40, 765)], fur, 10)
                f.shape([(x + ear * 120, 795), (x + ear * 120, 712), (x + ear * 72, 760)], light)
            elif ears == "horns":
                f.shape([(x + ear * 105, 805), (x + ear * 118, 665), (x + ear * 50, 765)], "F4E48A", 9)
        f.shape(ellipse(x, 900, 145, 135), fur, 10)
        if ears == "floppy":
            for ear in (-1, 1):
                f.shape(ellipse(x + ear * 140, 900, 48, 115), "8A5A33", 9)
        f.shape(ellipse(x, 970, 80, 56), light)
        if kind == "pig":
            f.shape(ellipse(x, 942, 46, 30), "F28AA0", 6)
            for hole in (-15, 15):
                f.shape(ellipse(x + hole, 942, 7, 11), "8A3A50")
        else:
            f.shape(ellipse(x, 932, 24, 17), "2A1A0A")
        return Anchors(x, 860, 55, 34, 993 if kind == "pig" else 985, 0.6, 1160, 90, fur, fur, "4A2A10")

    return draw


def blob(f: Frame, x, side, color, walk) -> Anchors:
    """Круглое существо: подходит для монстра, инопланетянина и всего, чего нет в наборе."""
    fill = color or "8E63C9"
    _legs(f, x, side, fill, fill, 1330, walk, 46)
    for antenna in (-1, 1):
        f.shape(stroke([(x + antenna * 50, 860), (x + antenna * 95, 730)], 18), fill, 7)
        f.shape(ellipse(x + antenna * 98, 715, 30, 30), "FFD92E", 8)
    f.shape(ellipse(x, 1115, 150, 290), fill, 11)
    f.shape(ellipse(x - 70, 960, 30, 60), "FFFFFF", alpha=0x90)
    return Anchors(x, 1030, 58, 44, 1170, 0.9, 1190, 135, fill, fill, "2A1A3A")


def robot(f: Frame, x, side, color, walk) -> Anchors:
    metal = color or "9AA3AE"
    _legs(f, x, side, "6B7480", "3A3F47", 1260, walk, 52)
    f.shape(rect(x - 120, 1030, x + 120, 1285), metal, 10)
    f.shape(rect(x - 70, 1085, x + 70, 1180), "3A3F47", 6)
    for dx, light in ((-38, "E8503A"), (0, "FFD92E"), (38, "4BAE5B")):
        f.shape(ellipse(x + dx, 1132, 14, 14), light)
    f.shape(rect(x - 32, 985, x + 32, 1035), "6B7480", 7)
    f.shape(stroke([(x, 750), (x, 680)], 16), "6B7480", 7)
    f.shape(ellipse(x, 665, 28, 28), "E8503A", 8)
    for ear in (-1, 1):
        f.shape(rect(x + ear * 135 - 22, 840, x + ear * 135 + 22, 920), "6B7480", 8)
    f.shape(rect(x - 130, 745, x + 130, 990), metal, 11)
    return Anchors(x, 840, 52, 38, 940, 0.75, 1085, 120, "6B7480", metal, "3A3F47")


def girl(f: Frame, x, side, color, walk) -> Anchors:
    hair = "8A3F1E"
    for tail_side in (-1, 1):
        f.shape(ellipse(x + tail_side * 125, 920, 55, 125), hair, 9)
    anchors = person(f, x, side, color or "F28AB2", walk)
    f.shape(ellipse(x + 75, 728, 34, 24), "E8503A", 6)
    return anchors


def grandpa(f: Frame, x, side, color, walk) -> Anchors:
    anchors = person(f, x, side, color or "9AA3AE", walk)
    f.shape(ellipse(x, 835, 126, 118), "F4C29B")
    for dx in (-112, 112):
        f.shape(ellipse(x + dx, 835, 30, 55), "E8E8EC", 6)
    f.shape([(x - 95, 915), (x + 95, 915), (x + 55, 1045), (x, 1080), (x - 55, 1045)], "E8E8EC", 8)
    return anchors


CHARACTERS = {"banana": banana, "cat": cat, "person": person, "girl": girl, "grandpa": grandpa,
              **{kind: _animal(kind) for kind in ANIMALS}, "robot": robot, "blob": blob}


def face(f: Frame, a: Anchors, pose: dict):
    look_x, look_y = pose["look"]
    k = a.eye_r / 47
    mood = pose["mood"]  # -1 грустный … 1 радостный
    for eye in (-a.eye_gap, a.eye_gap):
        ex, ey = a.face_x + eye, a.eye_y
        height = 56 * k * (1 - pose["blink"]) + 4
        f.shape(ellipse(ex, ey, a.eye_r, height), "FFFFFF", 7 * max(k, 0.8))
        if pose["blink"] < 0.6:
            pupil = ex + look_x * 17 * k, ey + look_y * 16 * k
            f.shape(ellipse(*pupil, 22 * k, min(24 * k, height - 4)), "2A1A0A")
            f.shape(ellipse(pupil[0] - 7 * k, pupil[1] - 8 * k, 7 * k, 7 * k), "FFFFFF")
        brow = ey - 82 * k - pose["brow"] * 30 * k
        inner = 1 if eye < 0 else -1
        tilt = (pose["brow"] * 14 + max(0.0, -mood) * -24) * inner * k  # грусть: внутренние концы вверх
        f.shape(stroke(bezier((ex - 40 * k, brow + tilt), (ex - 12 * k, brow - 18 * k), (ex + 12 * k, brow - 18 * k),
                              (ex + 40 * k, brow - tilt), 10), 17 * max(k, 0.75)), a.brow_color)
    if a.mouth_size == 1.0:
        for cheek in (-100, 100):
            f.shape(ellipse(a.face_x + cheek, a.mouth_y - 30, 28, 17), "FF8C5A", alpha=0x60, blur=3)

    x, y, s = a.face_x, a.mouth_y, a.mouth_size
    if pose["mouth"] > 0.12:
        open_h = (10 + 52 * pose["mouth"]) * s
        width = (56 - 14 * pose["mouth"]) * s
        half = [(x + width * math.cos(math.pi * i / 17), y + open_h * math.sin(math.pi * i / 17)) for i in range(18)]
        f.shape(half + [(x - width * 0.5, y - 12 * s), (x + width * 0.5, y - 12 * s)], "7A1F1F", 7 * max(s, 0.8))
        if open_h > 24 * s:
            f.shape(ellipse(x, y + open_h * 0.68, width * 0.5, open_h * 0.24), "FF6F7D")
        f.shape(rect(x - width * 0.55, y - 9 * s, x + width * 0.55, y + 4 * s), "FFFFFF")
    else:
        curve = (22 + 30 * pose["smile"]) * s if mood >= -0.1 else -30 * s * -mood
        wide = (42 + 24 * pose["smile"]) * s
        f.shape(stroke(bezier((x - wide, y - 6), (x - 22 * s, y + curve), (x + 22 * s, y + curve),
                              (x + wide, y - 6), 14), 13 * max(s, 0.75)), "6B1F1F")


def arm(f: Frame, a: Anchors, x, side, direction, hand, raised=False):
    """direction: -1 левая рука, +1 правая; hand — где ладонь."""
    shoulder = (x + direction * a.shoulder, a.shoulder_y)
    if raised:
        elbow = ((shoulder[0] + hand[0]) / 2 + direction * 70, (shoulder[1] + hand[1]) / 2 + 60)
    else:
        elbow = ((shoulder[0] + hand[0]) / 2 + direction * 25, max(shoulder[1], hand[1]) + 65)
    f.shape(stroke(bezier(shoulder, elbow, elbow, hand, 18), 34), a.arm_color, 8)
    f.shape(ellipse(hand[0], hand[1], 35, 40), a.hand_color, 8)


# ---------- фоны ----------

def _cloud(f, cx, cy, size=1.0):
    for dx, dy, r in ((-45, 10, 36), (0, -8, 52), (50, 12, 38)):
        f.shape(ellipse(cx + dx * size, cy + dy * size, r * size, r * 0.8 * size), "FFFFFF")


def room(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 1480), "7FD0E8")
    for i, band in enumerate(("8DD7EC", "9CDEEF", "ADE5F2")):
        f.shape(rect(-600, 520 + i * 260, 1700, 1480), band)
    f.shape(rect(300, 190, 780, 620), "FFFFFF", 14, "C98B4E")
    f.shape(rect(318, 208, 762, 602), "BDEBFF")
    _cloud(f, 420, 330)
    _cloud(f, 650, 460)
    f.shape(rect(532, 200, 548, 610), "C98B4E")
    f.shape(rect(310, 398, 770, 414), "C98B4E")
    f.shape(rect(-600, 1480, 1700, 2500), "E8A867", 6, "B8773F")
    for y in (1580, 1700, 1840):
        f.shape(rect(-600, y, 1700, y + 6), "D2904F")


def street(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 1400), "9AD8F7")
    f.shape(ellipse(900, 250, 90, 90), "FFE45C", 10, "FFC933")
    for x, y, size in ((200, 300, 1.4), (620, 170, 1.0)):
        _cloud(f, (x + t * 12 + 200) % 1500 - 200, y, size)
    for x, width, top, wall in ((-80, 300, 700, "F2A65A"), (250, 260, 860, "E87D72"), (540, 280, 620, "8FC1A9"),
                                (850, 320, 800, "C9A0DC")):
        f.shape(rect(x, top, x + width, 1400), wall, 8)
        for row in range(int((1400 - top - 90) // 150)):
            for column in range(2):
                wx, wy = x + 45 + column * (width - 155), top + 50 + row * 150
                f.shape(rect(wx, wy, wx + 65, wy + 85), "FFF4C2", 6)
    f.shape(rect(-600, 1400, 1700, 1660), "C9C9C9", 6, "8C8C8C")
    f.shape(rect(-600, 1660, 1700, 2500), "5E6470", 8, "3A3F47")
    for x in range(-500, 1600, 280):
        f.shape(rect(x, 1790, x + 150, 1812), "F2F2F2")


def forest(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 1420), "B8E7F5")
    _cloud(f, (260 + t * 10) % 1400 - 100, 260, 1.3)
    for x, y, r in ((0, 1180, 260), (300, 1250, 230), (620, 1200, 280), (980, 1230, 260)):
        f.shape(ellipse(x, y, r, r * 0.8), "86C98A")
    for x, top, size in ((90, 640, 1.15), (990, 560, 1.3), (420, 860, 0.75), (720, 900, 0.7)):
        f.shape(rect(x - 28 * size, top + 300 * size, x + 28 * size, 1420), "8A5A33", 8)
        for level, half in enumerate((110, 150, 190)):
            base = top + (150 + level * 120) * size
            f.shape([(x - half * size, base), (x, base - 200 * size), (x + half * size, base)], "2F8F5B", 8, "1F5C3B")
    f.shape(rect(-600, 1420, 1700, 2500), "6BBF59", 8, "47913A")
    for x, y in ((150, 1650), (520, 1760), (880, 1620), (330, 1870), (760, 1850)):
        for dx in (-22, 0, 22):
            f.shape([(x + dx - 9, y), (x + dx * 1.5, y - 45), (x + dx + 9, y)], "47913A")


def night(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 1420), "1E2A57")
    for i, (x, y) in enumerate(((90, 170), (260, 420), (420, 120), (610, 330), (980, 520), (150, 640), (750, 140))):
        r = 7 + 3 * math.sin(t * 3 + i)
        f.shape(ellipse(x, y, r, r), "FFF4C2")
    f.shape(ellipse(870, 270, 95, 95), "FFF1B8", 8, "E8D27A")
    for x, y, r in ((60, 1250, 280), (480, 1300, 300), (940, 1260, 300)):
        f.shape(ellipse(x, y, r, r * 0.8), "23406B")
    f.shape(rect(-600, 1420, 1700, 2500), "2E5A4A", 8, "1C3A30")


def beach(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 1100), "9AD8F7")
    f.shape(ellipse(190, 250, 100, 100), "FFE45C", 10, "FFC933")
    _cloud(f, (700 + t * 12) % 1400 - 100, 330, 1.2)
    f.shape(rect(-600, 1100, 1700, 1420), "2FA8C9", 6, "1F7E99")
    for row, y in enumerate((1170, 1260, 1340)):
        for x in range(-300, 1500, 300):
            shift = 40 * math.sin(t * 2 + row)
            f.shape(stroke([(x + shift + row * 90, y), (x + shift + 110 + row * 90, y)], 10), "BDEBFF")
    f.shape(rect(-600, 1420, 1700, 2500), "F6DC9A", 8, "D9B96A")
    f.shape(stroke(bezier((990, 1430), (960, 1100), (940, 900), (1000, 700), 14), 44), "8A5A33", 8)
    for tip in ((820, 640), (900, 560), (1110, 580), (1160, 720), (860, 760)):
        f.shape(stroke(bezier((1000, 700), (1000, 620), (tip[0], tip[1] - 60), tip, 12),
                       [56 * (1 - i / 12) + 6 for i in range(13)]), "2F8F5B", 7)


def space(f: Frame, t: float):
    f.shape(rect(-600, -600, 1700, 2500), "131033")
    for i in range(46):
        x, y = (i * 397) % 1180 - 50, (i * 613) % 1350 + 40
        r = 4 + 2 * math.sin(t * 2 + i)
        f.shape(ellipse(x, y, r, r), "FFFFFF")
    f.shape(ellipse(820, 340, 150, 150), "E87D72", 9)
    f.shape(stroke(bezier((600, 380), (700, 470), (940, 330), (1040, 270), 20), 26), "FFD92E", 7)
    f.shape(ellipse(180, 620, 62, 62), "8FC1A9", 8)
    f.shape(ellipse(540, 2250, 1100, 820), "9A93B8", 10, "5E577D")
    for x, y, r in ((200, 1640, 70), (850, 1760, 95), (470, 1850, 55)):
        f.shape(ellipse(x, y, r, r * 0.35), "7D759E")


BACKGROUNDS = {"room": room, "street": street, "forest": forest, "night": night, "beach": beach, "space": space}


# ---------- предметы: рисуются вокруг своего центра (cx, cy) ----------

def parcel(f: Frame, cx, cy, label: str, color: str | None):
    f.shape([(cx - 195, cy - 135), (cx - 150, cy - 190), (cx + 240, cy - 190), (cx + 195, cy - 135)], "E6B574", 8)
    f.shape([(cx + 195, cy - 135), (cx + 240, cy - 190), (cx + 240, cy + 110), (cx + 195, cy + 165)], "A8713C", 8)
    f.shape(rect(cx - 195, cy - 135, cx + 195, cy + 165), "CC9457", 8)
    f.shape([(cx - 30, cy - 135), (cx + 15, cy - 190), (cx + 75, cy - 190), (cx + 30, cy - 135)], "F2D49B")
    f.shape(rect(cx - 30, cy - 135, cx + 30, cy - 78), "F2D49B")
    if label:
        f.shape(rect(cx - 170, cy - 65, cx + 170, cy + 80), "FFFFFF", 6)
        f.text(label, cx, cy + 9, min(104, 520 // max(len(label), 1)), "1B1B1B", screen=False)
    f.shape(rect(cx - 150, cy + 112, cx - 60, cy + 126), "7A4E24")
    f.shape(rect(cx - 150, cy + 136, cx - 90, cy + 148), "7A4E24")


def ball(f: Frame, cx, cy, label: str, color: str | None):
    f.shape(ellipse(cx, cy, 160, 160), color or "E8503A", 9)
    f.shape(stroke(bezier((cx - 158, cy), (cx - 60, cy + 75), (cx + 60, cy + 75), (cx + 158, cy), 20), 38), "FFFFFF")
    f.shape(ellipse(cx - 60, cy - 75, 40, 28), "FFFFFF", alpha=0x50)


def flower(f: Frame, cx, cy, label: str, color: str | None):
    f.shape(stroke(bezier((cx, cy - 20), (cx + 40, cy + 60), (cx - 30, cy + 110), (cx, cy + 165), 14), 24),
            "3F9A4B", 6)
    f.shape(ellipse(cx + 55, cy + 95, 55, 26), "4BAE5B", 6)
    for i in range(6):
        angle = i * math.pi / 3
        f.shape(ellipse(cx + 85 * math.cos(angle), cy - 70 + 85 * math.sin(angle), 68, 68), color or "F28AB2", 7)
    f.shape(ellipse(cx, cy - 70, 62, 62), "FFD92E", 7)


def apple(f: Frame, cx, cy, label: str, color: str | None):
    fill = color or "E8503A"
    f.shape(ellipse(cx - 50, cy, 110, 140), fill, 9)
    f.shape(ellipse(cx + 50, cy, 110, 140), fill, 9)
    f.shape(ellipse(cx, cy + 5, 100, 130), fill)
    f.shape(stroke([(cx, cy - 115), (cx + 18, cy - 185)], 24), "8A5A33", 6)
    f.shape(ellipse(cx + 70, cy - 165, 55, 28), "4BAE5B", 6)
    f.shape(ellipse(cx - 85, cy - 50, 28, 45), "FFFFFF", alpha=0x60)


def gift(f: Frame, cx, cy, label: str, color: str | None):
    f.shape(rect(cx - 160, cy - 90, cx + 160, cy + 165), color or "8E63C9", 9)
    f.shape(rect(cx - 180, cy - 140, cx + 180, cy - 80), color or "A57AE0", 9)
    f.shape(rect(cx - 28, cy - 140, cx + 28, cy + 165), "FFD92E", 6)
    for way in (-1, 1):
        f.shape(ellipse(cx + way * 55, cy - 175, 55, 36), "FFD92E", 8)


def book(f: Frame, cx, cy, label: str, color: str | None):
    f.shape(rect(cx - 150, cy - 150, cx + 150, cy + 165), color or "3E7BE0", 10)
    f.shape(rect(cx - 150, cy + 120, cx + 150, cy + 148), "FFFFFF", 5)
    f.shape(rect(cx - 105, cy - 95, cx + 115, cy - 15), "FFF1DC", 6)
    if label:
        f.text(label, cx + 5, cy - 55, min(56, 300 // len(label)), "1B1B1B", screen=False)


def cake(f: Frame, cx, cy, label: str, color: str | None):
    f.shape(rect(cx - 175, cy - 20, cx + 175, cy + 160), "C98B4E", 9)
    f.shape(rect(cx - 175, cy - 55, cx + 175, cy + 10), color or "F28AB2", 8)
    for dx in (-130, -45, 45, 130):
        f.shape(ellipse(cx + dx, cy + 12, 30, 34), color or "F28AB2")
    f.shape(rect(cx - 12, cy - 140, cx + 12, cy - 55), "3E7BE0", 6)
    f.shape([(cx - 20, cy - 150), (cx, cy - 215), (cx + 20, cy - 150), (cx, cy - 135)], "FFC933", 5)


def fish(f: Frame, cx, cy, label: str, color: str | None):
    fill = color or "F59A3C"
    f.shape([(cx + 90, cy), (cx + 210, cy - 100), (cx + 180, cy), (cx + 210, cy + 100)], fill, 9)
    f.shape(ellipse(cx - 20, cy, 160, 105), fill, 9)
    f.shape(ellipse(cx - 105, cy - 22, 26, 26), "FFFFFF", 6)
    f.shape(ellipse(cx - 108, cy - 20, 12, 12), "1B1B1B")
    f.shape(stroke(bezier((cx - 30, cy - 75), (cx + 10, cy - 30), (cx + 10, cy + 30), (cx - 30, cy + 75), 12), 10),
            "3A2410")


def key(f: Frame, cx, cy, label: str, color: str | None):
    fill = color or "FFD92E"
    f.shape(rect(cx - 20, cy - 25, cx + 175, cy + 25), fill, 9)
    for dx in (95, 145):
        f.shape(rect(cx + dx, cy + 20, cx + dx + 30, cy + 85), fill, 8)
    f.shape(ellipse(cx - 90, cy, 100, 100), fill, 9)
    f.shape(ellipse(cx - 90, cy, 42, 42), "3A2410")


def star(f: Frame, cx, cy, label: str, color: str | None):
    points = []
    for i in range(10):
        r = 175 if i % 2 == 0 else 75
        angle = -math.pi / 2 + i * math.pi / 5
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    f.shape(points, color or "FFD92E", 10)
    f.shape(ellipse(cx - 30, cy - 20, 22, 30), "FFFFFF", alpha=0x70)


PROPS = {"parcel": parcel, "ball": ball, "flower": flower, "apple": apple, "gift": gift, "book": book,
         "cake": cake, "fish": fish, "key": key, "star": star}
