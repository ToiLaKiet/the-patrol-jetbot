# Luồng xử lý:
# Khởi tạo: đọc ảnh topomap theo thứ tự → CosPlace rút descriptor → tạo bộ lọc Bayesian.
# Mỗi localize(): ảnh BGR → descriptor → cập nhật belief → vector posterior theo node.

"""Match JetBot camera frames against a topomap using CosPlace and Bayesian filtering."""

import numpy as np

from .place_recognition.bayesian_querier import PlaceRecognitionTopologicalFilter
from navigation.localizer import Localizer
from navigation.images import image_paths, read_frame


class PlaceRecognition(Localizer):
    # Kiểm tra topomap liên tiếp từ 0, nạp CosPlace và rút descriptor của tất cả node một lần mỗi phiên.
    def __init__(self, topomap, checkpoint, device="cuda"):
        from .place_recognition.feature_extractor import FeatureExtractor

        self.map_paths = image_paths(topomap)
        if [int(path.stem) for path in self.map_paths] != list(range(len(self.map_paths))):
            raise ValueError("Ảnh topomap phải đánh số liên tiếp từ 0.")
        self.extractor = FeatureExtractor(checkpoint, device)
        # shortcut: rebuild descriptors each run; add a validated cache if startup becomes too slow.
        descriptors = np.stack([self.extractor(read_frame(path)) for path in self.map_paths])
        self.querier = PlaceRecognitionTopologicalFilter(descriptors)

    def warmup(self, frame):
        self.extractor(frame)

    def localize(self, frame):
        """Update Bayesian state once and return a posterior snapshot for all nodes."""
        self.querier.match(self.extractor(frame))
        return self.querier.belief.copy()

    def match(self, frame):
        """Compatibility API returning the strongest node and its probability."""
        posterior = self.localize(frame)
        node = int(np.argmax(posterior))
        return node, float(posterior[node])
