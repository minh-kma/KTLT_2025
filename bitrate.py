import csv
import json
import math
import subprocess
from typing import Any, Dict, List, Optional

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
) -> List[Dict[str, float]]:
    units: List[Dict[str, float]] = []

    for frame in raw_frames:
        frame_time = _safe_float(frame.get("best_effort_timestamp_time"))
        if frame_time is None:
            frame_time = _safe_float(frame.get("pkt_dts_time"))

        frame_size = _safe_float(frame.get("pkt_size"))

        if frame_time is None or frame_size is None:
            continue
        if frame_size < 0:
            continue

        units.append(
            {
                "time": frame_time,
                "size": frame_size,
                "duration": _safe_float(frame.get("pkt_duration_time")) or 0.0,
            }
        )

    units.sort(key=lambda x: x["time"])

    if not units:
        return units

    default_duration = 1.0 / fps

    for idx, unit in enumerate(units):
        unit_duration = unit["duration"]

        if unit_duration <= 0:
            if idx + 1 < len(units):
                unit_duration = max(0.0, units[idx + 1]["time"] - unit["time"])
            else:
                unit_duration = max(0.0, duration - unit["time"])

        if unit_duration <= 0:
            unit_duration = default_duration

        unit["duration"] = unit_duration

    return units


def _accumulate_bits_by_segment(
    units: List[Dict[str, float]],
    duration: float,
    segment_duration: float,
) -> List[float]:
    
    segment_count = int(math.ceil(duration / segment_duration))
    segment_bits = [0.0] * segment_count

    for unit in units:
        unit_start = unit["time"]
        unit_end = unit_start + unit["duration"]

        clipped_start = max(0.0, unit_start)
        clipped_end = min(duration, unit_end)
        clipped_duration = clipped_end - clipped_start

        if clipped_duration <= 0:
            continue

        unit_bits = unit["size"] * 8.0

        first_seg = int(clipped_start // segment_duration)
        last_seg = min(int((clipped_end - 1e-12) // segment_duration), segment_count - 1)

        for seg_idx in range(first_seg, last_seg + 1):
            seg_start = seg_idx * segment_duration
            seg_end = min(seg_start + segment_duration, duration)

            overlap = min(clipped_end, seg_end) - max(clipped_start, seg_start)
            if overlap > 0:
                segment_bits[seg_idx] += unit_bits * (overlap / clipped_duration)

    return segment_bits


def extract_segment_bitrate(context, output_path):
    video_path = context.video_path
    step = context.segment_duration

    metadata_path = output_path / "Metadata.json"
    with open(metadata_path, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    duration = metadata.get("container", {}).get("duration")
    overall_bitrate = metadata.get("container", {}).get("overall_bitrate")
    fps = metadata.get("video_stream", {}).get("fps_r")
    
    ffprobe_frames = _run_ffprobe(str(video_path))
    units = _build_timed_units_from_frames(
        ffprobe_frames.get("frames", []),
        duration,
        step,
        fps,
    )

    segment_bits = _accumulate_bits_by_segment(units, duration, step)

    segments: List[Dict[str, Any]] = []
    for seg_idx, bits in enumerate(segment_bits):
        start = seg_idx * step
        end = min(start + step, duration)
        interval_seconds = max(0.0, end - start)

        bitrate_bps = bits / interval_seconds if interval_seconds > 0 else 0.0
        bitrate_norm = round(bitrate_bps / overall_bitrate, 3)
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

    csv_path = output_path / "bitrate_series.csv"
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
