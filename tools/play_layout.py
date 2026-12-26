"""Stage coordinates of the play HUD. Mirrors layout_hud() and skill_arc() in
game_ui.gd: the pause corner moves into the side space of screens wider than
16:9, and the buttons follow an arc in the triangle under the road."""
from math import hypot

RIM = (674.0, 786.0)  # lower rim of the road at pitch -1.2, scale 1
VANISH = (1735.0, -124.0)
SKILL_RADIUS, ABILITY_RADIUS = 40.0, 58.0
ROAD_GAP, ARC_SAG = 10.0, 20.0
SKILL_INSET, ABILITY_FLOOR = 64.0, 670.0


def skill_arc(margin):
    """Centres of the three skills and the ability."""
    grow = min(1.15, 1 + margin / 900)
    skill, ability = SKILL_RADIUS * grow, ABILITY_RADIUS * grow
    slope = (VANISH[1] - RIM[1]) / (VANISH[0] - RIM[0])
    length = hypot(1, slope)
    inward = (-slope / length, 1 / length)
    off = (ROAD_GAP + ARC_SAG) * length

    def rim(x):
        return RIM[1] + (x - RIM[0]) * slope

    x = 1280 + margin - SKILL_INSET
    first = (x, rim(x) + skill * length + off)
    y = ABILITY_FLOOR - ability
    last = (1280 + (y - ability * length - off - rim(1280)) / slope, y)
    span = hypot(last[0] - first[0], last[1] - first[1])
    gap = (span - skill * 5 - ability) / 3
    out = []
    for i in range(3):
        u = (skill * 2 + gap) * i / span
        bend = ARC_SAG * 4 * u * (1 - u)
        out.append(tuple(first[k] + (last[k] - first[k]) * u - inward[k] * bend for k in (0, 1)))
    return out + [last]


def play_points(box_width, scale):
    margin = max(0.0, (box_width / scale - 1280) / 2)
    corner = -0.6 * margin
    buttons = skill_arc(margin)
    return {
        "pause": (62 + corner, 53),
        "tune": (186 + corner, 53),
        "auto": (338 + corner, 53),
        "skills": buttons[:3],
        "ability": buttons[3],
    }
