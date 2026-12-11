"""CPU-only YOLOv5 v6.1 export worker; exits before TensorRT starts building."""

import argparse
from pathlib import Path
import sys


def export_onnx(checkpoint, output, yolov5_dir, imgsz):
    # Upstream imports are confined to this worker, never the build coordinator.
    sys.path.insert(0, str(Path(yolov5_dir).resolve()))
    import onnx
    import torch
    from torch import nn

    from models.common import Conv
    from models.experimental import attempt_load
    from models.yolo import Detect
    from utils.activations import SiLU

    class Predictions(nn.Module):
        def __init__(self, model):
            super().__init__()
            self.model = model

        def forward(self, images):
            # Discard the three raw detection heads; HumanDetector uses decoded COCO output.
            return self.model(images)[0]

    model = attempt_load(str(checkpoint), map_location=torch.device("cpu"), inplace=True, fuse=True)
    model = model.float().eval()
    if model.nc != 80:
        raise ValueError("HumanDetector cần checkpoint YOLOv5 COCO 80 lớp.")
    for module in model.modules():
        if isinstance(module, Conv) and isinstance(module.act, nn.SiLU):
            module.act = SiLU()
        elif isinstance(module, Detect):
            module.inplace = False
            module.onnx_dynamic = False

    images = torch.zeros(1, 3, imgsz, imgsz)
    with torch.no_grad():
        model(images)
        model(images)
        # Match upstream v6.1's TensorRT 7 workaround, after populating the grid cache.
        for module in model.modules():
            if isinstance(module, Detect):
                module.anchor_grid = [grid[..., :1, :1, :] for grid in module.anchor_grid]
        torch.onnx.export(
            Predictions(model).eval(), images, str(output), opset_version=12,
            input_names=["images"], output_names=["output"], do_constant_folding=True,
        )

    graph = onnx.load(str(output))
    onnx.checker.check_model(graph)
    if len(graph.graph.input) != 1 or len(graph.graph.output) != 1:
        raise ValueError("ONNX phải có đúng một input và một output.")
    print("Đã kiểm tra ONNX: một input images, một output COCO.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--yolov5-dir", type=Path, required=True)
    parser.add_argument("--imgsz", type=int, required=True)
    args = parser.parse_args()
    export_onnx(args.checkpoint, args.output, args.yolov5_dir, args.imgsz)


if __name__ == "__main__":
    main()
