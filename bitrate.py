import csv
import json
import math
import subprocess
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path

def _safe_float(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _run_ffprobe(video_path: str) -> Dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_frames",
        "-show_entries",
        "frame=best_effort_timestamp_time,pkt_dts_time,pkt_duration_time,pkt_size",
        "-of", "json",
        video_path,
    ]

    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(f"Khong the trich xuat du lieu ffprobe: {result.stderr.strip()}")

    return json.loads(result.stdout)


def _build_timed_units_from_frames(
    raw_frames: List[Dict[str, Any]],
    duration: float,
    fps: Optional[float],
) -> List[Tuple[float, float, float]]:
    units: List[Tuple[float, float, float]] = []
    has_out_of_order = False
    prev_time = float("-inf")

    for frame in raw_frames:
        frame_time = _safe_float(frame.get("best_effort_timestamp_time"))
        if frame_time is None:
            frame_time = _safe_float(frame.get("pkt_dts_time"))

        frame_size = _safe_float(frame.get("pkt_size"))

        if frame_time is None or frame_size is None:
            continue
        if frame_size < 0:
            continue

        frame_duration = _safe_float(frame.get("pkt_duration_time")) or 0.0
        units.append((frame_time, frame_size, frame_duration))
        if frame_time < prev_time:
            has_out_of_order = True
        prev_time = frame_time

    if not units:
        return units

    if has_out_of_order:
        units.sort(key=lambda x: x[0])
    default_duration = (1.0 / fps) if fps and fps > 0 else 0.04
    normalized_units: List[Tuple[float, float, float]] = []

    for idx, unit in enumerate(units):
        unit_time, unit_size, unit_duration = unit

        if unit_duration <= 0:
            if idx + 1 < len(units):
                unit_duration = max(0.0, units[idx + 1][0] - unit_time)
            else:
                unit_duration = max(0.0, duration - unit_time)

        if unit_duration <= 0:
            unit_duration = default_duration

        normalized_units.append((unit_time, unit_size, unit_duration))

    return normalized_units


def _accumulate_bits_by_segment(
    units: List[Tuple[float, float, float]],
    duration: float,
    segment_duration: float,
) -> List[float]:
    if duration <= 0 or segment_duration <= 0:
        return []

    segment_count = int(math.ceil(duration / segment_duration))
    segment_bits = [0.0] * segment_count
    seg_dur = segment_duration
    dur = duration
    eps = 1e-12

    for unit in units:
        unit_start, unit_size, unit_duration = unit
        unit_end = unit_start + unit_duration

        clipped_start = max(0.0, unit_start)
        clipped_end = min(dur, unit_end)
        clipped_duration = clipped_end - clipped_start

        if clipped_duration <= 0:
            continue

        unit_bits = unit_size * 8.0

        first_seg = int(clipped_start // seg_dur)
        last_seg = min(int((clipped_end - eps) // seg_dur), segment_count - 1)

        if first_seg == last_seg:
            segment_bits[first_seg] += unit_bits
            continue

        for seg_idx in range(first_seg, last_seg + 1):
            seg_start = seg_idx * seg_dur
            seg_end = min(seg_start + seg_dur, dur)

            overlap = min(clipped_end, seg_end) - max(clipped_start, seg_start)
            if overlap > 0:
                segment_bits[seg_idx] += unit_bits * (overlap / clipped_duration)

    return segment_bits


def extract_segment_bitrate(video_path: Path, step: float, output_dir: Path):
    if step <= 0:
        raise ValueError("step phai lon hon 0")

    metadata_path = output_dir / "metadata.json"
    with open(metadata_path, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    duration = _safe_float(metadata.get("container", {}).get("duration")) or 0.0
    overall_bitrate = _safe_float(metadata.get("container", {}).get("overall_bitrate")) or 0.0
    fps = _safe_float(metadata.get("video_stream", {}).get("fps_r"))
    
    ffprobe_frames = _run_ffprobe(str(video_path))
    units = _build_timed_units_from_frames(
        ffprobe_frames.get("frames", []),
        duration,
        fps,
    )

    segment_bits = _accumulate_bits_by_segment(units, duration, step)

    segments: List[Dict[str, Any]] = []
    for seg_idx, bits in enumerate(segment_bits):
        start = seg_idx * step
        end = min(start + step, duration)
        interval_seconds = max(0.0, end - start)

        bitrate_bps = bits / interval_seconds if interval_seconds > 0 else 0.0
        bitrate_norm = round(bitrate_bps / overall_bitrate, 3) if overall_bitrate > 0 else 0.0
        segments.append(
            {
                "segment": seg_idx + 1,
                "start(s)": round(start, 3),
                "end(s)": round(end, 3),
                "bitrate(bps)": int(round(bitrate_bps)),
                "bitrate(kbps)": f"{bitrate_bps / 1000.0:.3f}",
                "bitrate_norm": bitrate_norm,
            }
        )

    csv_path = output_dir / "bitrate_series.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "segment",
                "start(s)",
                "end(s)",
                "bitrate(bps)",
                "bitrate(kbps)",
                "bitrate_norm",
            ],
        )
        writer.writeheader()
        writer.writerows(segments)
