"""YOLOv5 COCO detection using TensorRT 7/8, without Ultralytics.

Each instance owns an execution context; call detect from one worker only.
"""

from pathlib import Path

import cv2
import numpy as np


def letterbox(frame, height, width):
    """Return RGB NCHW input and actual resize/padding for inverse mapping."""
    if (not isinstance(frame, np.ndarray) or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3 or not frame.size):
        raise ValueError("Cần ảnh BGR uint8 có shape [H, W, 3].")
    h, w = frame.shape[:2]
    scale = min(width / w, height / h)
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    left, top = (width - new_w) // 2, (height - new_h) // 2
    image = np.full((height, width, 3), 114, dtype=np.uint8)
    image[top:top + new_h, left:left + new_w] = cv2.resize(frame, (new_w, new_h))
    image = np.ascontiguousarray(image[:, :, ::-1].transpose(2, 0, 1)[None])
    return image.astype(np.float32) / 255.0, (new_w / w, new_h / h, left, top)


def best_person(prediction, frame_shape, transform, confidence):
    """Decode [N,85] COCO output; return the strongest person in original pixels."""
    if prediction.ndim != 2 or prediction.shape[1] != 85 or not np.isfinite(prediction).all():
        raise ValueError("YOLOv5 COCO phải trả output hữu hạn [N, 85].")
    scores = prediction[:, 4] * prediction[:, 5]
    keep = ((prediction[:, 5:].argmax(axis=1) == 0) & (scores >= confidence)
            & (prediction[:, 2] > 0) & (prediction[:, 3] > 0))
    candidates, scores = prediction[keep], scores[keep]
    if not len(candidates):
        return False, None, None
    sx, sy, left, top = transform
    centers = candidates[:, :2]
    half_sizes = candidates[:, 2:4] / 2
    boxes = np.concatenate((centers - half_sizes, centers + half_sizes), axis=1)
    boxes = (boxes - np.array([left, top, left, top])) / np.array([sx, sy, sx, sy])
    h, w = frame_shape[:2]
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, w)
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, h)
    valid = (boxes[:, 2] > boxes[:, 0]) & (boxes[:, 3] > boxes[:, 1])
    if not valid.any():
        return False, None, None
    boxes, scores = boxes[valid], scores[valid]
    # Only the strongest box is returned; NMS cannot change that selection.
    best = scores.argmax()
    return True, tuple(float(x) for x in boxes[best]), float(scores[best])


class HumanDetector:
    def __init__(self, engine_path=None, confidence=0.4):
        if engine_path is None:
            engine_path = Path(__file__).resolve().parents[2] / "checkpoints" / "yolov5s.engine"
        engine_path = Path(engine_path)
        if engine_path.suffix != ".engine":
            raise ValueError("HumanDetector cần file TensorRT .engine.")
        if not engine_path.is_file():
            raise FileNotFoundError("Không thấy TensorRT engine: " + str(engine_path))
        if not 0 < confidence <= 1:
            raise ValueError("confidence phải trong (0, 1].")

        import torch
        import tensorrt as trt

        if not torch.cuda.is_available():
            raise RuntimeError("HumanDetector cần PyTorch CUDA và GPU NVIDIA.")
        torch.cuda.set_device(0)
        torch.cuda.init()
        self.logger = trt.Logger(trt.Logger.WARNING)
        self.runtime = trt.Runtime(self.logger)
        self.engine = self.runtime.deserialize_cuda_engine(engine_path.read_bytes())
        if self.engine is None:
            raise RuntimeError("Không load được engine; build lại với GPU/TensorRT của robot.")
        if self.engine.has_implicit_batch_dimension or self.engine.num_bindings != 2:
            raise ValueError("Cần engine YOLOv5 explicit batch, một input và một output.")
        inputs = [i for i in range(2) if self.engine.binding_is_input(i)]
        if len(inputs) != 1:
            raise ValueError("Engine phải có đúng một input.")
        self.input_idx = inputs[0]
        self.output_idx = 1 - self.input_idx
        shapes = [tuple(self.engine.get_binding_shape(i)) for i in range(2)]
        input_shape, output_shape = shapes[self.input_idx], shapes[self.output_idx]
        if (len(input_shape) != 4 or input_shape[:2] != (1, 3)
                or any(d <= 0 for shape in shapes for d in shape)
                or len(output_shape) != 3 or output_shape[0] != 1 or output_shape[2] != 85):
            raise ValueError("Cần input cố định [1,3,H,W] và output COCO [1,N,85].")
        self.context = self.engine.create_execution_context()
        if self.context is None:
            raise RuntimeError("Không tạo được TensorRT execution context.")
        self.height, self.width = input_shape[2:]
        self.buffers = []
        for i, shape in enumerate(shapes):
            dtype = np.dtype(trt.nptype(self.engine.get_binding_dtype(i)))
            if dtype not in (np.dtype("float32"), np.dtype("float16")):
                raise ValueError("Engine chỉ hỗ trợ I/O FP32 hoặc FP16.")
            torch_dtype = torch.float16 if dtype == np.dtype("float16") else torch.float32
            self.buffers.append(torch.empty(shape, dtype=torch_dtype, device="cuda:0"))
        self.bindings = [buffer.data_ptr() for buffer in self.buffers]
        self.confidence = confidence

    def detect(self, frame):
        import torch

        image, transform = letterbox(frame, self.height, self.width)
        with torch.cuda.device(0), torch.no_grad():
            self.buffers[self.input_idx].copy_(torch.from_numpy(image))
            torch.cuda.synchronize(0)
            if not self.context.execute_v2(self.bindings):
                raise RuntimeError("TensorRT inference thất bại.")
            torch.cuda.synchronize(0)
            prediction = self.buffers[self.output_idx].float().cpu().numpy()[0]
        return best_person(prediction, frame.shape, transform, self.confidence)
