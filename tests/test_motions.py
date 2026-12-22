import cv2
import numpy as np
import pytest
from drawing import COVER, CUT, Box, scene

from meme_server import catalogue as cat


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    return Box(tmp_path_factory.mktemp("box"))


def brightness(frame: np.ndarray) -> np.ndarray:
    c = cv2.resize(frame[..., :3], (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ np.float32([0.2126, 0.7152, 0.0722])


def flashing(frames: list[np.ndarray], fps: float) -> float:
    """The part of the picture that flashes more than three times in its worst second (WCAG 2.3.1)."""
    loop = [brightness(f) for f in frames] * max(2, int(np.ceil(2 * fps / len(frames))))
    turn, way, turns = loop[0].copy(), np.zeros((16, 16)), []
    for x in loop[1:]:
        dark = np.minimum(x, turn) < 0.8
        up, down = (x - turn >= 0.1) & dark, (turn - x >= 0.1) & dark
        turns.append((up & (way <= 0)) | (down & (way >= 0)))
        way = np.where(up, 1, np.where(down, -1, way))
        turn = np.where(up | down, x, np.where(way > 0, np.maximum(turn, x), np.where(way < 0, np.minimum(turn, x), turn)))
    second = round(fps)
    return max(float((np.sum(turns[i : i + second], 0) / 2 > 3).mean()) for i in range(max(1, len(turns) - second)))


@pytest.mark.parametrize("motion, target", [(m["id"], t) for m in cat.MOTIONS for t in m["targets"]])
def test_moves_loops_and_never_flashes(box, tmp_path, motion, target):
    for recipe in (COVER, CUT):
        s = scene({**recipe, "motion": {"id": motion, "target": target, "amount": 1, "fps": 15}}, box, tmp_path)
        frames = [np.asarray(f).copy() for f in s.frames(2)]
        assert len(frames) == s.time.frames > 5
        steps = [np.abs(b.astype(int) - a).mean() for a, b in zip(frames, frames[1:])]
        assert max(steps) > 0.1, "nothing moves"
        # The step from the last frame to the first is one like the others.
        assert np.abs(frames[-1].astype(int) - frames[0]).mean() <= max(max(steps), 1) * 1.15, "the loop jumps"
        assert min(f[..., 3].min() for f in frames) == 255, "the picture's edge shows"
        assert flashing(frames, s.time.fps) <= 0.25


def test_there_and_back(box, tmp_path):
    s = scene({**COVER, "motion": {"id": "slide", "loop": "pingpong"}}, box, tmp_path)
    frames = list(s.frames(2))
    n = len(frames)
    assert np.abs(frames[2].astype(int) - frames[n - 2]).mean() < 1


def test_clips_play_whole_with_the_motion_on_top(box, tmp_path):
    r = {"layers": [{"type": "picture", "asset": "moving"}]}
    s = scene(r, box, tmp_path)
    assert s.time.seconds == pytest.approx(0.6, abs=0.05)
    assert np.abs(s.frame(0).astype(int) - s.frame(s.time.frames - 1)).mean() > 0.3
    s = scene({**r, "motion": {"id": "shake", "seconds": 1}}, box, tmp_path)
    assert s.time.seconds >= 1 and s.time.cycles >= 1


def test_words_appear_one_by_one(box, tmp_path):
    for motion in ("typewriter", "wordpop"):
        s = scene({**COVER, "motion": {"id": motion}}, box, tmp_path)
        rest = scene(COVER, box, tmp_path).frame().astype(int)
        far = [np.abs(s.frame(phase=p) - rest).mean() for p in (0, 0.5, 0.65, 0.8, 0.95)]
        # It starts with every word there, so a still of it, or an app that doesn't loop, shows the joke.
        assert far[0] < 0.5 and far[1] > far[2] > far[3] > far[4], motion
