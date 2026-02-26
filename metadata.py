import subprocess, json
from pathlib import Path

def extract_metadata (video_path: Path, output_dir: Path):
    output_dir.mkdir(parents= True, exist_ok=True)
    metadata_file = output_dir / "metadata.json"
    
    cmd = [
        "ffprobe",
        "-v", "error",
        "-of", "json",
        "-show_format",
        "-show_streams",
        str(video_path)
    ]
    
    resulf = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr= subprocess.PIPE,
        text=True
    )
    
    if resulf.returncode != 0:
        raise RuntimeError(f"Khong the trich xuat metadata: {resulf.stderr}")
    
    raw_metadata = json.loads(resulf.stdout)
    
    format_info = raw_metadata.get("format", {})
    video_stream = None
    for s in raw_metadata.get("streams", []):
        if s.get("codec_type") == "video":
            video_stream = s
            break
        
    if video_stream is None:
        raise ValueError("Video khong co stream video !!")
    
    
    def parase_fps(fps_str):
        if fps_str and "/" in fps_str:
            num, denom = fps_str.split("/")
            try: 
                return float(num) / float(denom)
            except (ValueError, ZeroDivisionError):
                return None
            
        try:
            return float(fps_str)
        except (TypeError, ValueError):
            return None
     
    width = video_stream.get("width")
    heigh = video_stream.get("height")
    resolution = f"{width}*{heigh}" if width and heigh else None
    tags = format_info.get("tags", {})
    encoder = tags.get("encoder", "Unknown") if tags else "Unknown"
    fps = parase_fps(video_stream.get("r_frame_rate"))
    print(f"FPS : {fps}")
    
    metadata = {
        "container": {
            "duration": float(format_info.get("duration", 0)),
            "file_size": int(format_info.get("size", 0)),
            "overall_bitrate": (
                int(format_info.get("bit_rate"))
                if format_info.get("bit_rate") else None
            ),
            "format": format_info.get("format_name"),
            "encoder": encoder
        },
        "video_stream": {
            "codec": video_stream.get("codec_name"),
            "resolution": resolution,
            "fps_r": fps,
            "fps_avg": parase_fps(video_stream.get("avg_frame_rate")),
            "time_base": video_stream.get("time_base"),
            "start_time": float(video_stream.get("start_time", 0)),
        }
    }
    
    with open(metadata_file, "w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False)
        
    return metadata_file
