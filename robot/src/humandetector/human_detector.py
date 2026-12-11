from pathlib import Path


class HumanDetector:
    def __init__(self, engine_path=None):
        if engine_path is None:
            engine_path = Path(__file__).resolve().parents[2] / "checkpoints" / "yolo26n.engine"
        engine_path = Path(engine_path)
        if engine_path.suffix != ".engine":
            raise ValueError("HumanDetector cần file TensorRT .engine.")
        if not engine_path.is_file():
            raise FileNotFoundError("Không thấy TensorRT engine: " + str(engine_path))
        from ultralytics import YOLO
        self.model = YOLO(str(engine_path), task="detect")
    
    def detect(self, frame):
        results = self.model(frame)
        for result in results:
            boxes = result.boxes.xyxy.cpu().numpy()  # Get bounding boxes
            confidences = result.boxes.conf.cpu().numpy()  # Get confidences
            class_ids = result.boxes.cls.cpu().numpy()  # Get class IDs
            
            for box, conf, cls_id in zip(boxes, confidences, class_ids):
                if cls_id == 0:  # Assuming class ID 0 corresponds to 'person'
                    x1, y1, x2, y2 = box
                    return True, (x1, y1, x2, y2), conf
        return False, None, None
