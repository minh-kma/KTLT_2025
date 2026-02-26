from pathlib import Path
from tkinter import Tk, filedialog

from metadata import extract_metadata
from bitrate import compute_bitrate_segments
from visualize import plot_bitrate


def select_video():
    root = Tk()
    root.withdraw()
    video_path = filedialog.askopenfilename(
        title="Select video file",
        filetypes=[("Video files", "*.mp4 *.mkv *.avi *.mov")]
    )
    root.destroy()
    return Path(video_path) if video_path else None


def main():
    video_path = select_video()
    if not video_path:
        print("Không chọn video. Thoát chương trình.")
        return

    delta_t = float(input("Nhập Δt (giây cho mỗi segment): "))
    downscale_factor = int(input("Nhập hệ số downscale (>=1): "))

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    print("[1] Trích xuất metadata...")
    metadata_path = extract_metadata(video_path, output_dir)

    print("[2] Tính bitrate theo segment...")
    bitrate_csv = compute_bitrate_segments(
        metadata_path,
        delta_t,
        output_dir
    )

    print("[3] Vẽ đồ thị bitrate...")
    plot_path = plot_bitrate(
        bitrate_csv,
        downscale_factor,
        output_dir
    )

    print("Hoàn tất pipeline.")
    print(f"- CSV: {bitrate_csv}")
    print(f"- Plot: {plot_path}")


if __name__ == "__main__":
    main()