"""Regression tests for legacy SOG-sequence path resolution.

Sequence playback remains internal compatibility code; new animation development
uses the 4DGS package architecture documented in docs/FOUR_DGS_ARCHITECTURE.md.
"""
import re


def map_frame(frame, start, end, offset=0, mode="hold"):
    value = frame + offset
    if mode == "loop":
        length = end - start + 1
        return start + ((value - start) % length)
    return min(max(value, start), end)


def resolve(pattern, frame):
    match = re.search(r"(#+)", pattern)
    if match:
        return pattern[:match.start()] + str(frame).zfill(len(match.group(1))) + pattern[match.end():]
    match = re.search(r"%0(\d+)d", pattern)
    if match:
        token = match.group(0)
        return pattern.replace(token, str(frame).zfill(int(match.group(1))), 1)
    raise ValueError("missing frame token")


def test_hold_mapping():
    assert map_frame(-5, 1, 10) == 1
    assert map_frame(20, 1, 10) == 10
    assert map_frame(5, 1, 10, 2) == 7


def test_loop_mapping():
    assert map_frame(11, 1, 10, mode="loop") == 1
    assert map_frame(0, 1, 10, mode="loop") == 10
    assert map_frame(1, 1, 10, -1, "loop") == 10


def test_hash_resolution():
    assert resolve("shot.####.sog", 12) == "shot.0012.sog"
    assert resolve("shot.##.sog", -2) == "shot.-2.sog"


def test_printf_resolution():
    assert resolve("shot.%04d.sog", 12) == "shot.0012.sog"
    assert resolve("shot.%02d.sog", -2) == "shot.-2.sog"


def test_missing_token_rejected():
    try:
        resolve("shot.sog", 1)
    except ValueError:
        return
    raise AssertionError("missing frame token must fail")
