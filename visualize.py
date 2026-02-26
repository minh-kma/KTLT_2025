import csv
from pathlib import Path
import statistics
import matplotlib.pyplot as plt


def load_bitrate_csv(csv_path: Path):
    segments = []
    bitrate_norm = []
    bitrate_kbps = []

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            segments.append(int(row["segment_index"]))
            bitrate_norm.append(float(row["bitrate_norm"]))
            bitrate_kbps.append(float(row["bitrate(kbps)"]))

    return segments, bitrate_norm, bitrate_kbps


def downscale_series(x, y, factor: int):
    if factor <= 1:
        return x, y

    ds_x, ds_y = [], []

    for i in range(0, len(y), factor):
        chunk_y = y[i:i + factor]
        chunk_x = x[i:i + factor]

        if not chunk_y:
            continue

        ds_x.append(chunk_x[0])
        ds_y.append(max(chunk_y))  # giữ spike – đúng plotbitrate.py

    return ds_x, ds_y


def plot_bitrate(
    csv_path: Path,
    downscale_factor: int,
    output_dir: Path = Path("output")
):
    output_dir.mkdir(parents=True, exist_ok=True)
    output_img = output_dir / "bitrate_plot.png"

    segments, bitrate_norm, _ = load_bitrate_csv(csv_path)
    mean_value = statistics.mean(bitrate_norm)

    plot_x, plot_y = downscale_series(
        segments, bitrate_norm, downscale_factor
    )

    plt.figure(figsize=(12, 5))
    plt.plot(plot_x, plot_y, linewidth=1)

    # Mean line
    plt.axhline(
        y=mean_value,
        linestyle="--",
        linewidth=1,
        label=f"Mean = {mean_value:.2f}"
    )

    plt.xlabel("Segment index")
    plt.ylabel("Normalized bitrate")
    plt.title("Bitrate variation over time (normalized)")
    plt.legend()
    plt.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_img, dpi=150)
    plt.close()

    return output_img