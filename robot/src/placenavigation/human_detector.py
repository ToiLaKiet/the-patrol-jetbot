class HumanDectector:
    def __init__(self):
        from ultralytics import YOLO
        self.model = YOLO("robot/src/placenavigation/human_detector.pt")
    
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
