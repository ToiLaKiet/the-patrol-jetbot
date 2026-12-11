"""Export YOLOv5 v6.1 on CPU, then build FP16 with TensorRT 7/8 trtexec."""

import argparse
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROBOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CHECKPOINT = ROBOT_DIR / "checkpoints" / "yolov5s.pt"
DEFAULT_YOLOV5_DIR = ROBOT_DIR / ".cache" / "yolov5"
DEFAULT_TRTEXEC = Path("/usr/src/tensorrt/bin/trtexec")


def validate_engine(path, imgsz):
    """Check the same static binding contract used by HumanDetector."""
    import tensorrt as trt

    logger = trt.Logger(trt.Logger.WARNING)
    with trt.Runtime(logger) as runtime:
        engine = runtime.deserialize_cuda_engine(Path(path).read_bytes())
        if engine is None:
            raise RuntimeError("Không load được engine vừa build.")
        with engine:
            if engine.has_implicit_batch_dimension or engine.num_bindings != 2:
                raise ValueError("Engine cần explicit batch, đúng một input và một output.")
            inputs = [i for i in range(2) if engine.binding_is_input(i)]
            if len(inputs) != 1:
                raise ValueError("Engine phải có đúng một input.")
            input_idx = inputs[0]
            output_idx = 1 - input_idx
            input_shape = tuple(engine.get_binding_shape(input_idx))
            output_shape = tuple(engine.get_binding_shape(output_idx))
            if (input_shape != (1, 3, imgsz, imgsz)
                    or len(output_shape) != 3 or output_shape[0] != 1
                    or output_shape[1] <= 0 or output_shape[2] != 85):
                raise ValueError("Engine cần input [1,3,H,W] và output COCO [1,N,85].")
            if any(engine.get_binding_dtype(i) not in (trt.float32, trt.float16)
                   for i in range(2)):
                raise ValueError("Engine chỉ hỗ trợ I/O FP32 hoặc FP16.")


def build_engine(checkpoint=DEFAULT_CHECKPOINT, yolov5_dir=DEFAULT_YOLOV5_DIR,
                 imgsz=320, workspace=0.25, trtexec=None):
    checkpoint = Path(checkpoint).resolve()
    exporter = Path(yolov5_dir).resolve() / "export.py"
    if checkpoint.suffix != ".pt":
        raise ValueError("Checkpoint phải là file YOLOv5 .pt.")
    if not checkpoint.is_file():
        raise FileNotFoundError("Không thấy checkpoint: " + str(checkpoint))
    if not exporter.is_file():
        raise FileNotFoundError("Cần checkout YOLOv5 v6.1 tại: " + str(exporter.parent))
    if (imgsz <= 0 or imgsz % 32 or not math.isfinite(workspace)
            or workspace < 1 / 1024):
        raise ValueError("imgsz phải > 0 và chia hết cho 32; workspace phải hữu hạn và >= 1 MiB.")
    if trtexec is None:
        trtexec = str(DEFAULT_TRTEXEC) if DEFAULT_TRTEXEC.is_file() else "trtexec"
    executable = shutil.which(str(trtexec))
    if executable is None:
        raise FileNotFoundError("Không thấy trtexec của TensorRT; chọn đường dẫn bằng --trtexec.")

    # Keep this parent free of torch/CUDA while the TensorRT builder is running.
    # Fresh paths prevent failed exports from reusing an older successful engine.
    with tempfile.TemporaryDirectory(dir=str(checkpoint.parent)) as directory:
        onnx = Path(directory) / checkpoint.with_suffix(".onnx").name
        engine = onnx.with_suffix(".engine")
        print("Bước 1/2: export ONNX trên CPU (opset 12, một output).", flush=True)
        subprocess.run([
            sys.executable, str(Path(__file__).resolve().with_name("export_onnx.py")),
            "--checkpoint", str(checkpoint), "--output", str(onnx),
            "--yolov5-dir", str(exporter.parent), "--imgsz", str(imgsz),
        ], cwd=str(exporter.parent), check=True)
        if not onnx.is_file() or onnx.stat().st_size == 0:
            raise RuntimeError("Export thất bại: không tạo được ONNX.")
        # Retain ONNX even if the more expensive engine build fails.
        # Python 3.6 Path.replace() returns None; keep the destination explicitly.
        saved_onnx = checkpoint.with_suffix(".onnx")
        onnx.replace(saved_onnx)
        onnx = saved_onnx
        workspace_mib = int(workspace * 1024)
        log = checkpoint.with_suffix(".build.log")
        print("Đã lưu:", onnx, flush=True)
        print("Bước 2/2: trtexec FP16, workspace {} MiB. Log: {}".format(
            workspace_mib, log), flush=True)
        with log.open("w") as output:
            try:
                subprocess.run([
                    executable, "--onnx=" + str(onnx), "--saveEngine=" + str(engine),
                    "--explicitBatch", "--fp16", "--workspace=" + str(workspace_mib),
                    "--buildOnly",
                ], stdout=output, stderr=subprocess.STDOUT, check=True)
            except subprocess.CalledProcessError as error:
                raise RuntimeError("Build TensorRT thất bại; xem log: " + str(log)) from error
        if not engine.is_file() or engine.stat().st_size == 0:
            raise RuntimeError("Không tạo được engine; xem log: " + str(log))
        validate_engine(engine, imgsz)
        engine.replace(checkpoint.with_suffix(".engine"))
        print("Đã lưu:", checkpoint.with_suffix(".engine"), flush=True)
    return checkpoint.with_suffix(".engine")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", nargs="?", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--yolov5-dir", type=Path, default=DEFAULT_YOLOV5_DIR)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--workspace", type=float, default=0.25,
                        help="Workspace build, đơn vị GiB (mặc định 0.25 = 256 MiB); không giới hạn tổng RAM.")
    parser.add_argument("--trtexec", type=Path, help="Đường dẫn trtexec, mặc định tìm trong TensorRT hoặc PATH.")
    args = parser.parse_args(argv)
    build_engine(args.checkpoint, args.yolov5_dir, args.imgsz, args.workspace, args.trtexec)


if __name__ == "__main__":
    main()
