"""Stage coordinates of the play HUD. Mirrors layout_hud() in game_ui.gd: the pause
corner and the skill column move into the side space of screens wider than 16:9."""
from math import hypot

RIM = (674.0, 786.0)  # lower rim of the road at pitch -1.2, scale 1
VANISH = (1500.0, -25.0)


def play_points(box_width, scale):
    margin = max(0.0, (box_width / scale - 1280) / 2)
    corner = -0.6 * margin
    slope = (VANISH[1] - RIM[1]) / (VANISH[0] - RIM[0])
    x = 1280 + margin - 84
    y = RIM[1] + (x - RIM[0]) * slope + (46 + 12) * hypot(1, slope)
    step = min(106, (622 - y) / 3)  # four buttons: three skills, then the ability
    return {
        "pause": (62 + corner, 53),
        "tune": (186 + corner, 53),
        "auto": (338 + corner, 53),
        "skills": [(x, y + step * slot) for slot in range(3)],
        "ability": (x, y + step * 3),
    }
