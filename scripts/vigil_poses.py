"""Contact sheet of Vigil's body in fixed poses: python scripts/vigil_poses.py [out.png]"""

import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image

from glyphforge.runtime.offline import render_still
from glyphforge.scene import load_scene_class

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"
POSES = {
    "calm": {"gaze": (-0.2, -0.12)},
    "curious": {"gaze": (0.75, -0.35), "pupil": 0.55, "upper": 1.0, "lower": 1.0},
    "wary": {"gaze": (-0.8, 0.25), "pupil": 0.24, "upper": 0.52, "lower": 0.55, "blood": 0.35},
    "furious": {"pupil": 0.15, "upper": 0.72, "lower": 0.5, "blood": 1.0},
    "sleepy": {"gaze": (0.1, 0.5), "upper": 0.3, "lower": 0.8},
    "asleep": {"upper": 0.0, "lower": 0.0},
}


def pose_picture(
    values: dict, size: tuple[int, int] = (1600, 900), iris: str = "crimson"
) -> Image.Image:
    """One still with the resting pose replaced by ``values``."""
    scene_class = load_scene_class(SCENE)

    class Posed(scene_class):
        def render(self, ctx):
            return self.body.draw(replace(self.pose, **values))

    Posed.iris = iris
    return render_still(Posed(), 1.0, size)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out/vigil-poses.png")
    sheet = Image.new("RGB", (1920, 1620))
    for i, values in enumerate(POSES.values()):
        picture = pose_picture(values).resize((960, 540), Image.Resampling.LANCZOS)
        sheet.paste(picture, (960 * (i % 2), 540 * (i // 2)))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    for iris in ("crimson", "amber"):
        pose_picture(POSES["calm"], iris=iris).save(out.with_name(f"vigil-{iris}.png"))
    print(f"saved {out}")
