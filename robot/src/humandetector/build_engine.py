"""Export a local detection checkpoint through ONNX to a TensorRT engine."""

import argparse
import math
from pathlib import Path
import sys


DEFAULT_CHECKPOINT = Path(__file__).resolve().parents[2] / "checkpoints" / "yolo26n.pt"


def build_engine(checkpoint=DEFAULT_CHECKPOINT, imgsz=320, workspace=1.0, opset=12):
    checkpoint = Path(checkpoint).resolve()
    if checkpoint.suffix != ".pt":
        raise ValueError("Checkpoint phải là file .pt.")
    if not checkpoint.is_file():
        raise FileNotFoundError("Không thấy checkpoint: " + str(checkpoint))
    if imgsz <= 0 or imgsz % 32:
        raise ValueError("imgsz phải là số dương chia hết cho 32.")
    if not math.isfinite(workspace) or workspace <= 0 or opset <= 0:
        raise ValueError("workspace và opset phải > 0, workspace phải hữu hạn.")
    if sys.version_info < (3, 8):
        raise RuntimeError("YOLO26 cần môi trường Ultralytics mới; Python 3.6 của robot không phù hợp.")

    import torch
    import tensorrt  # Check the installed runtime before starting export.
    from ultralytics import YOLO

    if not torch.cuda.is_available():
        raise RuntimeError("Build TensorRT cần GPU NVIDIA và PyTorch có CUDA.")
    print("TensorRT:", tensorrt.__version__, flush=True)
    # Ultralytics exports ONNX first, then builds an engine with its metadata header.
    output = YOLO(str(checkpoint), task="detect").export(
        format="engine", device=0, imgsz=imgsz, batch=1, dynamic=False,
        half=True, workspace=workspace, opset=opset, simplify=False,
    )
    engine = Path(output)
    onnx = checkpoint.with_suffix(".onnx")
    if not engine.is_file() or not onnx.is_file():
        raise RuntimeError("Export chưa tạo đủ file .onnx và .engine.")
    print("ONNX:", onnx, flush=True)
    print("Engine:", engine, flush=True)
    return engine


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", nargs="?", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--workspace", type=float, default=1.0, help="Workspace build tối đa, đơn vị GiB.")
    parser.add_argument("--opset", type=int, default=12)
    args = parser.parse_args(argv)
    build_engine(args.checkpoint, args.imgsz, args.workspace, args.opset)


if __name__ == "__main__":
    main()
