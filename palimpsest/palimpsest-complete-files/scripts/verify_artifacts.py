#!/usr/bin/env python3
"""Compact integrity and signal checks for generated PALIMPSEST artifacts."""

from __future__ import annotations

import json
import re
import wave
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def read_wav(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        sample_rate = handle.getframerate()
        samples = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(np.float64)
    return sample_rate, samples / 32768.0


def main() -> None:
    model_path = ROOT / "public" / "palimpsest-model.json"
    model_text = model_path.read_text(encoding="utf-8")
    model = json.loads(model_text)
    assert len(model["cells"]) == 64
    assert model["frameSize"] == 256
    assert "ride_key" not in model_text and "track_wkb" not in model_text
    assert not re.search(r'\b(?:37|55)\.\d{3,}\b', model_text)

    table_rate, table = read_wav(ROOT / "public" / "audio" / "palimpsest-64x256.wav")
    assert table_rate == 48_000
    assert len(table) == 64 * 256
    frames = table.reshape(64, 256)
    assert float(np.max(np.abs(np.mean(frames, axis=1)))) < 2e-4
    peaks = np.max(np.abs(frames), axis=1)
    assert float(np.min(peaks)) > 0.94 and float(np.max(peaks)) < 0.97
    adjacent = np.abs(np.diff(frames, axis=1))
    seam = np.abs(frames[:, 0] - frames[:, -1])
    assert np.all(seam <= np.max(adjacent, axis=1) * 1.15 + 1e-6)

    preview_rate, preview = read_wav(ROOT / "public" / "audio" / "palimpsest-preview.wav")
    assert preview_rate == 48_000
    assert 12.8 < len(preview) / preview_rate < 12.9
    rms = float(np.sqrt(np.mean(preview**2)))
    assert 0.05 < rms < 0.5
    assert float(np.max(np.abs(preview))) <= 0.93
    print(
        json.dumps(
            {
                "cells": len(model["cells"]),
                "table_samples": len(table),
                "preview_seconds": round(len(preview) / preview_rate, 3),
                "preview_rms": round(rms, 4),
                "max_frame_dc": round(float(np.max(np.abs(np.mean(frames, axis=1)))), 7),
                "privacy_scan": "pass",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
