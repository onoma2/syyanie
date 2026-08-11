#!/usr/bin/env python3
"""Build the PALIMPSEST data model and wavetable from ride-track EWKB.

The raw tracks never leave the build machine. Public artifacts contain only
standardized motif statistics, a transition graph, and synthesized waveforms.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np


EARTH_RADIUS_M = 6_371_000.0
SEGMENTS_PER_TRACK = 32
PROFILE_SAMPLES = 32
CELL_COUNT = 64
FRAME_SIZE = 256
HARMONIC_COUNT = 32
RANDOM_SEED = 20260811


@dataclass
class Track:
    key: str
    auto_meters: float
    auto_seconds: float
    declared_points: int
    coords: np.ndarray


def parse_ewkb_linestring_z(hex_text: str) -> np.ndarray:
    raw = bytes.fromhex(hex_text.strip())
    byte_order = raw[0]
    if byte_order not in (0, 1):
        raise ValueError(f"Unsupported WKB byte order: {byte_order}")
    endian = "<" if byte_order == 1 else ">"
    offset = 1
    geometry_type = struct.unpack_from(endian + "I", raw, offset)[0]
    offset += 4
    base_type = geometry_type & 0xFF
    if base_type != 2:
        raise ValueError(f"Expected LineString, got WKB type {geometry_type:#x}")
    has_z = bool(geometry_type & 0x80000000)
    has_m = bool(geometry_type & 0x40000000)
    has_srid = bool(geometry_type & 0x20000000)
    dimensions = 2 + int(has_z) + int(has_m)
    if has_srid:
        offset += 4
    point_count = struct.unpack_from(endian + "I", raw, offset)[0]
    offset += 4
    dtype = np.dtype(endian + "f8")
    values = np.frombuffer(raw, dtype=dtype, count=point_count * dimensions, offset=offset)
    if values.size != point_count * dimensions:
        raise ValueError("Truncated WKB coordinate payload")
    return values.reshape(point_count, dimensions).astype(np.float64, copy=True)


def load_tracks(source: Path) -> list[Track]:
    csv.field_size_limit(64 * 1024 * 1024)
    tracks: list[Track] = []
    with source.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            coords = parse_ewkb_linestring_z(row["track_wkb_hex"])
            tracks.append(
                Track(
                    key=row["ride_key"],
                    auto_meters=float(row["auto_meters"]),
                    auto_seconds=float(row["auto_seconds"]),
                    declared_points=int(row["num_points"]),
                    coords=coords,
                )
            )
    if not tracks:
        raise ValueError("No tracks found")
    return tracks


def local_metric(coords: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lon = np.deg2rad(coords[:, 0])
    lat = np.deg2rad(coords[:, 1])
    lon0 = float(lon[0])
    lat0 = float(lat[0])
    x = (lon - lon0) * math.cos(float(np.mean(lat))) * EARTH_RADIUS_M
    y = (lat - lat0) * EARTH_RADIUS_M
    xy = np.column_stack((x, y))
    if coords.shape[1] >= 3:
        time_axis = coords[:, 2] - coords[0, 2]
    else:
        time_axis = np.arange(len(coords), dtype=np.float64)
    return xy, time_axis


def cumulative_distance(xy: np.ndarray) -> np.ndarray:
    steps = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    steps = np.where(np.isfinite(steps), steps, 0.0)
    return np.concatenate(([0.0], np.cumsum(steps)))


def resample_by_distance(xy: np.ndarray, time_axis: np.ndarray, count: int) -> tuple[np.ndarray, np.ndarray]:
    distance = cumulative_distance(xy)
    keep = np.concatenate(([True], np.diff(distance) > 1e-6))
    distance = distance[keep]
    xy = xy[keep]
    time_axis = time_axis[keep]
    if len(distance) < 2 or distance[-1] <= 0:
        return np.repeat(xy[:1], count, axis=0), np.linspace(0.0, 1.0, count)
    target = np.linspace(0.0, float(distance[-1]), count)
    result = np.column_stack(
        (
            np.interp(target, distance, xy[:, 0]),
            np.interp(target, distance, xy[:, 1]),
        )
    )
    result_time = np.interp(target, distance, time_axis)
    return result, result_time


def wrap_angle(value: np.ndarray | float) -> np.ndarray | float:
    return (value + np.pi) % (2.0 * np.pi) - np.pi


def interpolate_profile(values: np.ndarray, count: int = PROFILE_SAMPLES) -> np.ndarray:
    if len(values) == 0:
        return np.zeros(count, dtype=np.float64)
    if len(values) == 1:
        return np.repeat(values, count)
    x_old = np.linspace(0.0, 1.0, len(values))
    x_new = np.linspace(0.0, 1.0, count)
    return np.interp(x_new, x_old, values)


def segment_track(track: Track) -> tuple[list[np.ndarray], list[np.ndarray], dict]:
    xy, time_axis = local_metric(track.coords)
    total_distance = cumulative_distance(xy)[-1]
    resampled_xy, resampled_t = resample_by_distance(
        xy, time_axis, SEGMENTS_PER_TRACK * PROFILE_SAMPLES + 1
    )
    all_features: list[np.ndarray] = []
    all_profiles: list[np.ndarray] = []
    origin = resampled_xy[0]
    route_scale = max(float(total_distance), 1.0)

    for index in range(SEGMENTS_PER_TRACK):
        start = index * PROFILE_SAMPLES
        stop = (index + 1) * PROFILE_SAMPLES + 1
        points = resampled_xy[start:stop]
        times = resampled_t[start:stop]
        delta = np.diff(points, axis=0)
        step_length = np.linalg.norm(delta, axis=1)
        headings = np.unwrap(np.arctan2(delta[:, 1], delta[:, 0]))
        turns = wrap_angle(np.diff(headings))
        duration_steps = np.diff(times)
        safe_dt = np.where(duration_steps > 1e-4, duration_steps, np.nan)
        speeds = np.divide(step_length, safe_dt, out=np.zeros_like(step_length), where=np.isfinite(safe_dt))
        positive_speeds = speeds[speeds > 0]
        segment_length = float(np.sum(step_length))
        displacement = float(np.linalg.norm(points[-1] - points[0]))
        segment_duration = max(float(times[-1] - times[0]), 1e-3)
        mean_heading = float(math.atan2(points[-1, 1] - points[0, 1], points[-1, 0] - points[0, 0]))
        signed_turn = float(np.sum(turns)) if len(turns) else 0.0
        absolute_turn = float(np.sum(np.abs(turns))) if len(turns) else 0.0
        straightness = displacement / max(segment_length, 1e-6)
        mean_speed = segment_length / segment_duration
        speed_irregularity = (
            float(np.std(positive_speeds) / max(np.mean(positive_speeds), 1e-6))
            if len(positive_speeds) > 1
            else 0.0
        )
        radial = float(np.linalg.norm(points[len(points) // 2] - origin) / route_scale)
        progress = (index + 0.5) / SEGMENTS_PER_TRACK

        turn_profile = interpolate_profile(turns / np.pi)
        if len(positive_speeds) > 1:
            normalized_speed = speeds / max(float(np.mean(positive_speeds)), 1e-6) - 1.0
        else:
            normalized_speed = np.zeros_like(speeds)
        speed_profile = interpolate_profile(np.nan_to_num(normalized_speed, nan=0.0))
        profile = np.concatenate((turn_profile, speed_profile))
        feature = np.array(
            [
                math.cos(mean_heading),
                math.sin(mean_heading),
                np.clip(signed_turn / np.pi, -2.0, 2.0),
                np.clip(absolute_turn / np.pi, 0.0, 4.0),
                np.clip(straightness, 0.0, 1.0),
                math.log1p(max(mean_speed, 0.0)),
                np.clip(speed_irregularity, 0.0, 4.0),
                np.clip(segment_duration / max(track.auto_seconds, 1.0), 0.0, 1.0),
                np.clip(radial, 0.0, 2.0),
                progress,
            ],
            dtype=np.float64,
        )
        all_features.append(feature)
        all_profiles.append(profile)

    duration_from_geometry = float(time_axis[-1] - time_axis[0]) if len(time_axis) else 0.0
    track_stats = {
        "points": int(len(track.coords)),
        "metric_distance": float(total_distance),
        "auto_distance": track.auto_meters,
        "geometry_duration": duration_from_geometry,
        "auto_duration": track.auto_seconds,
    }
    return all_features, all_profiles, track_stats


def deterministic_kmeans(matrix: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    mean = matrix.mean(axis=0)
    std = matrix.std(axis=0)
    std = np.where(std < 1e-8, 1.0, std)
    normalized = (matrix - mean) / std
    rng = np.random.default_rng(RANDOM_SEED)
    centroids = np.empty((k, normalized.shape[1]), dtype=np.float64)
    first = int(rng.integers(0, len(normalized)))
    centroids[0] = normalized[first]
    nearest = np.sum((normalized - centroids[0]) ** 2, axis=1)
    for idx in range(1, k):
        candidate = int(np.argmax(nearest))
        centroids[idx] = normalized[candidate]
        nearest = np.minimum(nearest, np.sum((normalized - centroids[idx]) ** 2, axis=1))

    labels = np.zeros(len(normalized), dtype=np.int32)
    for _ in range(80):
        distances = np.sum((normalized[:, None, :] - centroids[None, :, :]) ** 2, axis=2)
        new_labels = np.argmin(distances, axis=1).astype(np.int32)
        if np.array_equal(labels, new_labels):
            break
        labels = new_labels
        for idx in range(k):
            members = normalized[labels == idx]
            if len(members):
                centroids[idx] = members.mean(axis=0)
            else:
                farthest = int(np.argmax(np.min(distances, axis=1)))
                centroids[idx] = normalized[farthest]
    raw_centroids = centroids * std + mean
    return labels, raw_centroids, mean, std


def build_transitions(labels: np.ndarray) -> np.ndarray:
    counts = np.full((CELL_COUNT, CELL_COUNT), 0.08, dtype=np.float64)
    for track_index in range(len(labels) // SEGMENTS_PER_TRACK):
        sequence = labels[
            track_index * SEGMENTS_PER_TRACK : (track_index + 1) * SEGMENTS_PER_TRACK
        ]
        for source, target in zip(sequence[:-1], sequence[1:]):
            counts[int(source), int(target)] += 1.0
        counts[int(sequence[-1]), int(sequence[0])] += 0.25
    return counts / counts.sum(axis=1, keepdims=True)


def order_cells(centroids: np.ndarray, transitions: np.ndarray, counts: np.ndarray) -> np.ndarray:
    scaled = centroids.copy()
    spread = np.where(scaled.std(axis=0) < 1e-8, 1.0, scaled.std(axis=0))
    scaled = (scaled - scaled.mean(axis=0)) / spread
    remaining = set(range(CELL_COUNT))
    current = int(np.argmax(counts))
    order = [current]
    remaining.remove(current)
    while remaining:
        candidates = np.array(sorted(remaining), dtype=np.int32)
        distance = np.linalg.norm(scaled[candidates] - scaled[current], axis=1)
        relation = transitions[current, candidates] + transitions[candidates, current]
        score = distance - 2.2 * relation / max(float(relation.max()), 1e-9)
        current = int(candidates[int(np.argmin(score))])
        order.append(current)
        remaining.remove(current)
    return np.array(order, dtype=np.int32)


def remap_model(
    labels: np.ndarray,
    centroids: np.ndarray,
    profiles: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    counts = np.bincount(labels, minlength=CELL_COUNT)
    transitions = build_transitions(labels)
    order = order_cells(centroids, transitions, counts)
    inverse = np.empty_like(order)
    inverse[order] = np.arange(CELL_COUNT, dtype=np.int32)
    new_labels = inverse[labels]
    new_centroids = centroids[order]
    new_counts = counts[order]
    new_transitions = transitions[np.ix_(order, order)]
    cell_profiles = np.zeros((CELL_COUNT, profiles.shape[1]), dtype=np.float64)
    for idx in range(CELL_COUNT):
        members = profiles[new_labels == idx]
        cell_profiles[idx] = members.mean(axis=0) if len(members) else 0.0
    return new_labels, new_centroids, cell_profiles, new_counts, new_transitions


def synthesize_wavetable(
    centroids: np.ndarray, cell_profiles: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    frames = np.zeros((CELL_COUNT, FRAME_SIZE), dtype=np.float64)
    harmonic_amplitudes = np.zeros((CELL_COUNT, HARMONIC_COUNT + 1), dtype=np.float64)
    harmonic_phases = np.zeros((CELL_COUNT, HARMONIC_COUNT + 1), dtype=np.float64)
    phase_axis = np.arange(FRAME_SIZE, dtype=np.float64) / FRAME_SIZE

    irregularity = centroids[:, 6]
    turn_energy = centroids[:, 3]
    irregularity = (irregularity - irregularity.min()) / max(float(np.ptp(irregularity)), 1e-9)
    turn_energy = (turn_energy - turn_energy.min()) / max(float(np.ptp(turn_energy)), 1e-9)

    for idx in range(CELL_COUNT):
        turn_profile = cell_profiles[idx, :PROFILE_SAMPLES]
        speed_profile = cell_profiles[idx, PROFILE_SAMPLES:]
        signature = turn_profile + 0.55 * speed_profile
        spectrum = np.fft.rfft(signature - np.mean(signature), n=64)
        spectral_shape = np.abs(spectrum)
        spectral_shape /= max(float(spectral_shape.max()), 1e-9)
        brightness = float(np.clip(0.18 + 0.52 * turn_energy[idx] + 0.30 * irregularity[idx], 0.0, 1.0))
        slope = 2.15 - 1.1 * brightness
        wave_frame = np.zeros(FRAME_SIZE, dtype=np.float64)
        for harmonic in range(1, HARMONIC_COUNT + 1):
            data_bin = min(harmonic, len(spectrum) - 1)
            texture = 0.22 + 0.78 * spectral_shape[data_bin]
            amplitude = texture / (harmonic**slope)
            if harmonic == 1:
                amplitude = max(amplitude, 0.72)
            angle = float(np.angle(spectrum[data_bin]))
            angle += harmonic * float(centroids[idx, 2]) * 0.17
            harmonic_amplitudes[idx, harmonic] = amplitude
            harmonic_phases[idx, harmonic] = angle
            wave_frame += amplitude * np.sin(2.0 * np.pi * harmonic * phase_axis + angle)
        wave_frame -= float(np.mean(wave_frame))
        wave_frame /= max(float(np.max(np.abs(wave_frame))), 1e-9)
        frames[idx] = wave_frame * 0.96
        harmonic_amplitudes[idx] /= max(float(harmonic_amplitudes[idx].max()), 1e-9)
    return frames, harmonic_amplitudes, harmonic_phases


def top_transitions(transitions: np.ndarray, count: int = 6) -> tuple[np.ndarray, np.ndarray]:
    indices = np.argsort(transitions, axis=1)[:, ::-1][:, :count]
    probabilities = np.take_along_axis(transitions, indices, axis=1)
    probabilities /= probabilities.sum(axis=1, keepdims=True)
    return indices.astype(np.int32), probabilities


def build_cells(
    centroids: np.ndarray,
    counts: np.ndarray,
    transitions: np.ndarray,
    harmonic_amplitudes: np.ndarray,
    harmonic_phases: np.ndarray,
    frames: np.ndarray,
) -> list[dict]:
    indices, probabilities = top_transitions(transitions)
    count_norm = counts / max(float(counts.max()), 1.0)
    speed = centroids[:, 5]
    speed_norm = (speed - speed.min()) / max(float(np.ptp(speed)), 1e-9)
    turn = centroids[:, 2]
    turn_norm = (turn - turn.min()) / max(float(np.ptp(turn)), 1e-9)
    irregularity = centroids[:, 6]
    irregularity_norm = (irregularity - irregularity.min()) / max(float(np.ptp(irregularity)), 1e-9)
    cells: list[dict] = []
    for idx in range(CELL_COUNT):
        pitch = int(round(3.0 + 18.0 * (0.48 * turn_norm[idx] + 0.34 * speed_norm[idx] + 0.18 * centroids[idx, 9])))
        gate = float(np.clip(0.18 + 0.72 * centroids[idx, 4], 0.12, 0.92))
        wave_preview = np.interp(
            np.linspace(0, FRAME_SIZE, 64, endpoint=False),
            np.arange(FRAME_SIZE),
            frames[idx],
        )
        harmonics = []
        for harmonic in range(1, HARMONIC_COUNT + 1):
            amplitude = float(harmonic_amplitudes[idx, harmonic])
            angle = float(harmonic_phases[idx, harmonic])
            harmonics.append(
                [
                    round(amplitude * math.sin(angle), 6),
                    round(amplitude * math.cos(angle), 6),
                ]
            )
        cells.append(
            {
                "id": idx,
                "density": round(float(count_norm[idx]), 6),
                "direction": [round(float(centroids[idx, 0]), 6), round(float(centroids[idx, 1]), 6)],
                "turn": round(float(centroids[idx, 2]), 6),
                "curvature": round(float(centroids[idx, 3]), 6),
                "straightness": round(float(centroids[idx, 4]), 6),
                "pace": round(float(speed_norm[idx]), 6),
                "irregularity": round(float(irregularity_norm[idx]), 6),
                "pitchSemitones": pitch,
                "gate": round(gate, 6),
                "next": [
                    {"id": int(target), "p": round(float(probability), 6)}
                    for target, probability in zip(indices[idx], probabilities[idx])
                ],
                "wave": [round(float(value), 6) for value in wave_preview],
                "harmonics": harmonics,
            }
        )
    return cells


def choose_next(
    rng: np.random.Generator,
    current: int,
    cells: list[dict],
    transitions: np.ndarray,
    adaptive_weights: np.ndarray,
    vector: float,
    variation: float,
) -> tuple[int, float]:
    candidates = np.argsort(transitions[current])[::-1][:10]
    angle = vector * 2.0 * np.pi
    control_vector = np.array([math.cos(angle), math.sin(angle)])
    scores = []
    for candidate in candidates:
        direction = np.array(cells[int(candidate)]["direction"])
        alignment = float(np.dot(direction, control_vector))
        relation = math.log(float(transitions[current, candidate]) + 1e-9)
        adaptive_pull = math.log(0.04 + float(adaptive_weights[candidate]))
        scores.append(relation + 1.35 * alignment + (1.1 - 2.2 * variation) * adaptive_pull)
    scores_array = np.array(scores)
    temperature = 0.22 + 1.25 * variation
    scores_array = (scores_array - scores_array.max()) / temperature
    weights = np.exp(scores_array)
    weights /= weights.sum()
    selected_position = int(rng.choice(len(candidates), p=weights))
    selected = int(candidates[selected_position])
    direction = np.array(cells[selected]["direction"])
    mismatch = float(np.clip((1.0 - np.dot(direction, control_vector)) * 0.5, 0.0, 1.0))
    return selected, mismatch


def simulate_sequence(cells: list[dict], transitions: np.ndarray, ticks: int = 96) -> list[dict]:
    rng = np.random.default_rng(RANDOM_SEED + 7)
    adaptive_weights = np.full(CELL_COUNT, 0.12, dtype=np.float64)
    state = int(np.argmax([cell["density"] for cell in cells]))
    pressure = 0.0
    events: list[dict] = []
    for tick in range(ticks):
        vector = float((0.5 + 0.24 * math.sin(tick * 0.17) + 0.12 * math.sin(tick * 0.071 + 1.2)) % 1.0)
        variation = float(np.clip(0.36 + 0.22 * math.sin(tick * 0.113 + 0.7), 0.02, 0.98))
        state, mismatch = choose_next(
            rng, state, cells, transitions, adaptive_weights, vector, variation
        )
        pressure += 0.22 + 0.74 * mismatch + 0.18 * cells[state]["irregularity"]
        fired = pressure >= 1.0
        if fired:
            pressure -= 1.0
            adaptive_weights[state] += 0.22
        adaptive_weights *= 0.997
        adaptive_weights /= max(float(adaptive_weights.max()), 1.0)
        events.append(
            {
                "tick": tick,
                "cell": state,
                "fire": fired,
                "pitchSemitones": cells[state]["pitchSemitones"],
                "gate": cells[state]["gate"],
                "pressure": round(float(pressure), 6),
                "vector": round(vector, 6),
                "variation": round(variation, 6),
                "mismatch": round(mismatch, 6),
            }
        )
    return events


def write_wav(path: Path, samples: np.ndarray, sample_rate: int = 48_000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = np.round(clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm.tobytes())


def render_audio_preview(frames: np.ndarray, sequence: list[dict]) -> np.ndarray:
    sample_rate = 48_000
    tick_seconds = 60.0 / 112.0 / 4.0
    samples_per_tick = int(round(sample_rate * tick_seconds))
    output = np.zeros(samples_per_tick * len(sequence), dtype=np.float64)
    phase = 0.0
    amplitude = 0.0
    current_pitch = 7
    for tick_index, event in enumerate(sequence):
        if event["fire"]:
            current_pitch = int(event["pitchSemitones"])
            amplitude = 0.88
        frequency = 55.0 * (2.0 ** ((current_pitch + 12) / 12.0))
        frame = frames[int(event["cell"])]
        next_frame = frames[int(sequence[min(tick_index + 1, len(sequence) - 1)]["cell"])]
        start = tick_index * samples_per_tick
        for local in range(samples_per_tick):
            blend = local / max(samples_per_tick - 1, 1)
            position = phase * FRAME_SIZE
            base_index = int(position) % FRAME_SIZE
            next_index = (base_index + 1) % FRAME_SIZE
            fraction = position - math.floor(position)
            value_a = frame[base_index] * (1.0 - fraction) + frame[next_index] * fraction
            value_b = next_frame[base_index] * (1.0 - fraction) + next_frame[next_index] * fraction
            value = value_a * (1.0 - blend) + value_b * blend
            output[start + local] = value * amplitude
            phase = (phase + frequency / sample_rate) % 1.0
            amplitude *= 0.99972
    peak = max(float(np.max(np.abs(output))), 1e-9)
    return output * (0.92 / peak)


def write_c_header(
    path: Path,
    frames: np.ndarray,
    cells: list[dict],
    transitions: np.ndarray,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.round(np.clip(frames, -1.0, 1.0) * 32767.0).astype(np.int16)
    top_ids, top_probabilities = top_transitions(transitions, count=4)
    probability_bytes = np.round(top_probabilities * 255.0).astype(np.uint8)
    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "// Generated from anonymized aggregate movement motifs.",
        f"constexpr uint8_t kPalimpsestCellCount = {CELL_COUNT};",
        f"constexpr uint16_t kPalimpsestFrameSize = {FRAME_SIZE};",
        "",
        f"static const int16_t kPalimpsestWavetable[{CELL_COUNT}][{FRAME_SIZE}] = {{",
    ]
    for frame in pcm:
        lines.append("  {" + ",".join(str(int(value)) for value in frame) + "},")
    lines.extend(["};", "", f"static const uint8_t kPalimpsestNext[{CELL_COUNT}][4] = {{"])
    for row in top_ids:
        lines.append("  {" + ",".join(str(int(value)) for value in row) + "},")
    lines.extend(["};", "", f"static const uint8_t kPalimpsestProbability[{CELL_COUNT}][4] = {{"])
    for row in probability_bytes:
        lines.append("  {" + ",".join(str(int(value)) for value in row) + "},")
    lines.extend(
        [
            "};",
            "",
            f"static const int8_t kPalimpsestPitchSemitones[{CELL_COUNT}] = {{",
            "  " + ",".join(str(int(cell["pitchSemitones"])) for cell in cells),
            "};",
            "",
            f"static const uint8_t kPalimpsestGate[{CELL_COUNT}] = {{",
            "  " + ",".join(str(int(round(float(cell["gate"]) * 255.0))) for cell in cells),
            "};",
            "",
        ]
    )
    lines.append(f"static const int8_t kPalimpsestDirection[{CELL_COUNT}][2] = {{")
    for cell in cells:
        direction = cell["direction"]
        x = int(round(float(direction[0]) * 127.0))
        y = int(round(float(direction[1]) * 127.0))
        lines.append(f"  {{{x},{y}}},")
    lines.extend(
        [
            "};",
            "",
            f"static const uint8_t kPalimpsestIrregularity[{CELL_COUNT}] = {{",
            "  " + ",".join(str(int(round(float(cell["irregularity"]) * 255.0))) for cell in cells),
            "};",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def rounded_stats(values: list[float]) -> dict:
    array = np.asarray(values, dtype=np.float64)
    return {
        "min": round(float(np.min(array)), 3),
        "median": round(float(np.median(array)), 3),
        "mean": round(float(np.mean(array)), 3),
        "max": round(float(np.max(array)), 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    tracks = load_tracks(args.source)

    features: list[np.ndarray] = []
    profiles: list[np.ndarray] = []
    track_stats: list[dict] = []
    for track in tracks:
        track_features, track_profiles, stats = segment_track(track)
        features.extend(track_features)
        profiles.extend(track_profiles)
        track_stats.append(stats)
    feature_matrix = np.vstack(features)
    profile_matrix = np.vstack(profiles)
    labels, centroids, _, _ = deterministic_kmeans(feature_matrix, CELL_COUNT)
    labels, centroids, cell_profiles, counts, transitions = remap_model(
        labels, centroids, profile_matrix
    )
    frames, harmonic_amplitudes, harmonic_phases = synthesize_wavetable(
        centroids, cell_profiles
    )
    cells = build_cells(
        centroids,
        counts,
        transitions,
        harmonic_amplitudes,
        harmonic_phases,
        frames,
    )
    sequence = simulate_sequence(cells, transitions)

    point_counts = [stats["points"] for stats in track_stats]
    distances = [stats["auto_distance"] for stats in track_stats]
    durations = [stats["auto_duration"] for stats in track_stats]
    distance_errors = [
        abs(stats["metric_distance"] - stats["auto_distance"]) / max(stats["auto_distance"], 1.0)
        for stats in track_stats
    ]
    duration_errors = [
        abs(stats["geometry_duration"] - stats["auto_duration"]) / max(stats["auto_duration"], 1.0)
        for stats in track_stats
    ]
    profile = {
        "source": args.source.name,
        "privacy": "Raw coordinates and ride identifiers are excluded from all public artifacts.",
        "tracks": len(tracks),
        "points": int(sum(point_counts)),
        "segments": int(len(feature_matrix)),
        "cells": CELL_COUNT,
        "pointCount": rounded_stats(point_counts),
        "distanceMeters": rounded_stats(distances),
        "durationSeconds": rounded_stats(durations),
        "totalDistanceKm": round(float(sum(distances)) / 1000.0, 3),
        "totalDurationHours": round(float(sum(durations)) / 3600.0, 3),
        "medianDistanceReconciliationError": round(float(np.median(distance_errors)), 6),
        "medianDurationReconciliationError": round(float(np.median(duration_errors)), 6),
        "coordinateDimensions": int(tracks[0].coords.shape[1]),
        "thirdDimensionRole": "monotonic time in seconds",
    }
    model = {
        "name": "PALIMPSEST",
        "version": 1,
        "frameSize": FRAME_SIZE,
        "harmonics": HARMONIC_COUNT,
        "profile": profile,
        "cells": cells,
        "demoSequence": sequence,
    }

    public_dir = root / "public"
    artifact_dir = root / "artifacts"
    model_path = public_dir / "palimpsest-model.json"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "data-profile.json").write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_wav(public_dir / "audio" / "palimpsest-64x256.wav", frames.reshape(-1))
    preview = render_audio_preview(frames, sequence)
    write_wav(public_dir / "audio" / "palimpsest-preview.wav", preview)
    write_c_header(root / "firmware" / "palimpsest_model.h", frames, cells, transitions)

    summary = {
        "model": str(model_path),
        "tracks": len(tracks),
        "points": int(sum(point_counts)),
        "distance_km": profile["totalDistanceKm"],
        "duration_hours": profile["totalDurationHours"],
        "median_distance_error": profile["medianDistanceReconciliationError"],
        "median_duration_error": profile["medianDurationReconciliationError"],
        "preview_seconds": round(len(preview) / 48_000.0, 3),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
