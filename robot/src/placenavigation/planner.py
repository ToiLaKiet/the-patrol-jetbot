"""GNM adapter for the shared navigation planner interface.

Positions are normalized: pair with navigation.pd_controller.waypoint_to_velocity.
"""

from navigation.planner import Planner


class GNMPlanner(Planner):
    def __init__(self, checkpoint, device="cuda"):
        from .gnm import load_gnm

        self.model = load_gnm(checkpoint, device)
        self.context_size = self.model.context_size
        self.num_waypoints = self.model.len_trajectory_pred
        self.device = next(self.model.parameters()).device

    def prepare_frame(self, frame):
        from utils import preprocess_frame

        return preprocess_frame(frame).unsqueeze(0)

    def predict(self, context, goal):
        import torch

        if len(context) != self.context_size + 1:
            raise ValueError("Số ảnh context không khớp planner.")
        with torch.no_grad():
            distance, prediction = self.model(torch.cat(list(context), dim=1).to(self.device),
                                              goal.to(self.device))
        if (tuple(distance.shape) != (1, 1)
                or tuple(prediction.shape) != (1, self.num_waypoints, 4)
                or not torch.isfinite(distance).all().item()
                or not torch.isfinite(prediction).all().item()):
            raise ValueError("GNM phải trả distance [1,1] và waypoint [1,K,4] hữu hạn.")
        return prediction[0].cpu().numpy()
