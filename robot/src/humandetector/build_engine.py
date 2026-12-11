"""Build YOLOv5 v6.1 through ONNX using the upstream TensorRT 7 exporter."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROBOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CHECKPOINT = ROBOT_DIR / "checkpoints" / "yolov5s.pt"
DEFAULT_YOLOV5_DIR = ROBOT_DIR / ".cache" / "yolov5"


def build_engine(checkpoint=DEFAULT_CHECKPOINT, yolov5_dir=DEFAULT_YOLOV5_DIR,
                 imgsz=320, workspace=1):
    checkpoint = Path(checkpoint).resolve()
    exporter = Path(yolov5_dir).resolve() / "export.py"
    if checkpoint.suffix != ".pt":
        raise ValueError("Checkpoint phải là file YOLOv5 .pt.")
    if not checkpoint.is_file():
        raise FileNotFoundError("Không thấy checkpoint: " + str(checkpoint))
    if not exporter.is_file():
        raise FileNotFoundError("Cần checkout YOLOv5 v6.1 tại: " + str(exporter.parent))
    if imgsz <= 0 or imgsz % 32 or workspace <= 0:
        raise ValueError("imgsz phải > 0 và chia hết cho 32; workspace phải > 0.")

    import torch
    import tensorrt

    if not torch.cuda.is_available():
        raise RuntimeError("Build TensorRT cần GPU NVIDIA và PyTorch có CUDA.")
    print("TensorRT:", tensorrt.__version__, flush=True)
    # Upstream may log export failures without exiting nonzero; use fresh outputs.
    with tempfile.TemporaryDirectory(dir=str(checkpoint.parent)) as directory:
        weights = Path(directory) / checkpoint.name
        shutil.copyfile(str(checkpoint), str(weights))
        subprocess.run([
            sys.executable, str(exporter), "--weights", str(weights),
            "--include", "engine", "--device", "0", "--imgsz", str(imgsz),
            "--batch-size", "1", "--half", "--workspace", str(workspace),
        ], cwd=str(exporter.parent), check=True)
        for suffix in (".onnx", ".engine"):
            output = weights.with_suffix(suffix)
            if not output.is_file() or output.stat().st_size == 0:
                raise RuntimeError("Export thất bại; xem log YOLOv5: thiếu " + suffix)
        for suffix in (".onnx", ".engine"):
            output = checkpoint.with_suffix(suffix)
            weights.with_suffix(suffix).replace(output)
            print("Đã lưu:", output, flush=True)
    return checkpoint.with_suffix(".engine")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", nargs="?", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--yolov5-dir", type=Path, default=DEFAULT_YOLOV5_DIR)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--workspace", type=int, default=1, help="Workspace build tối đa, đơn vị GiB.")
    args = parser.parse_args(argv)
    build_engine(args.checkpoint, args.yolov5_dir, args.imgsz, args.workspace)


if __name__ == "__main__":
    main()
