#!/usr/bin/env python3
"""Independent SOG v2 validation oracle for GSplatTools.

Usage:
    python tests/validate_sog.py path/to/scene.sog

This intentionally does not import the Nuke plugin. It validates archive structure and
reproduces the reference SOG v2 decoding equations with Pillow/NumPy.
"""
from __future__ import annotations

import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image


def _image(archive: zipfile.ZipFile, name: str) -> np.ndarray:
    with Image.open(io.BytesIO(archive.read(name))) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError(f"{name}: expected RGBA image, got {rgba.shape}")
    return rgba.reshape(-1, 4)


def _require_codebook(section: dict, name: str) -> np.ndarray:
    values = np.asarray(section.get("codebook", []), dtype=np.float32)
    if values.shape != (256,) or not np.isfinite(values).all():
        raise ValueError(f"{name}: expected a finite 256-entry codebook")
    return values


def decode_primary(path: Path) -> dict:
    with zipfile.ZipFile(path, "r") as archive:
        metadata = json.loads(archive.read("meta.json"))
        if metadata.get("version") != 2:
            raise ValueError(f"Expected SOG v2, got {metadata.get('version')!r}")
        count = int(metadata.get("count", 0))
        if count <= 0:
            raise ValueError("SOG count must be positive")

        means = metadata["means"]
        scales_meta = metadata["scales"]
        quats_meta = metadata["quats"]
        sh0_meta = metadata["sh0"]
        arrays = {
            "means_l": _image(archive, means["files"][0]),
            "means_u": _image(archive, means["files"][1]),
            "scales": _image(archive, scales_meta["files"][0]),
            "quats": _image(archive, quats_meta["files"][0]),
            "sh0": _image(archive, sh0_meta["files"][0]),
        }
        capacities = {name: len(array) for name, array in arrays.items()}
        if min(capacities.values()) < count:
            raise ValueError(f"Property image capacity below count: {capacities}")
        arrays = {name: array[:count] for name, array in arrays.items()}

        minimum = np.asarray(means["mins"], dtype=np.float32)
        maximum = np.asarray(means["maxs"], dtype=np.float32)
        packed = arrays["means_l"][:, :3].astype(np.uint16)
        packed |= arrays["means_u"][:, :3].astype(np.uint16) << 8
        log_position = minimum + packed.astype(np.float32) / 65535.0 * (maximum - minimum)
        positions = np.sign(log_position) * np.expm1(np.abs(log_position))

        scale_codebook = _require_codebook(scales_meta, "scales")
        scales = np.exp(scale_codebook[arrays["scales"][:, :3]])

        quat_pixels = arrays["quats"]
        modes = quat_pixels[:, 3].astype(np.int16) - 252
        if np.any((modes < 0) | (modes > 3)):
            bad = np.flatnonzero((modes < 0) | (modes > 3))[0]
            raise ValueError(f"Quaternion alpha invalid at splat {bad}")
        components = (quat_pixels[:, :3].astype(np.float32) / 255.0 - 0.5) * math.sqrt(2.0)
        omitted = np.sqrt(np.maximum(0.0, 1.0 - np.sum(components * components, axis=1)))
        quaternions = np.empty((count, 4), dtype=np.float32)
        for mode in range(4):
            row_indices = np.flatnonzero(modes == mode)
            stored_axes = [axis for axis in range(4) if axis != mode]
            quaternions[row_indices, mode] = omitted[row_indices]
            quaternions[np.ix_(row_indices, stored_axes)] = components[row_indices]
        quaternions /= np.linalg.norm(quaternions, axis=1, keepdims=True)

        sh0_codebook = _require_codebook(sh0_meta, "sh0")
        sh0 = sh0_codebook[arrays["sh0"][:, :3]]
        opacity = arrays["sh0"][:, 3].astype(np.float32) / 255.0

    decoded = {
        "positions": positions,
        "scales": scales,
        "quaternions": quaternions,
        "sh0": sh0,
        "opacity": opacity,
    }
    for name, array in decoded.items():
        if not np.isfinite(array).all():
            raise ValueError(f"{name}: decoded non-finite values")
    return {"metadata": metadata, "decoded": decoded, "capacities": capacities}


def _stats(array: np.ndarray) -> str:
    values = array if array.ndim > 1 else array[:, None]
    return f"min={values.min(0).tolist()} max={values.max(0).tolist()} mean={values.mean(0).tolist()}"


def main() -> int:
    default = Path(__file__).resolve().parents[1] / "examples" / "Vegetables HQ - LichtFeld Studio.sog"
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    result = decode_primary(path)
    metadata = result["metadata"]
    print(f"PASS: {path}")
    print(f"SOG v{metadata['version']} | {metadata['count']:,} splats")
    print(f"image capacities: {result['capacities']}")
    for name, array in result["decoded"].items():
        print(f"{name}: {_stats(array)}")
    norms = np.linalg.norm(result["decoded"]["quaternions"], axis=1)
    print(f"quaternion norm error max={np.max(np.abs(norms - 1.0)):.8g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
