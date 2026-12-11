"""Model-independent waypoint planner contract."""

from abc import ABC, abstractmethod


class Planner(ABC):
    """Expose context_size (previous frames) and num_waypoints.

    Input frames are BGR uint8. prepare_frame returns model-specific data.
    predict receives oldest-to-newest prepared context including the current
    frame, plus a prepared goal. Output is a NumPy [K,2] or [K,4] array:
    [x,y] or [x,y,cos_yaw,sin_yaw], forward x/left y. Position units must match the controller injected into
    navigate/run_live; each backend documents its planner/controller pairing.
    """

    @abstractmethod
    def prepare_frame(self, frame):
        raise NotImplementedError

    @abstractmethod
    def predict(self, context, goal):
        raise NotImplementedError

    def warmup(self, frame):
        goal = self.prepare_frame(frame)
        self.predict([goal] * (self.context_size + 1), goal)
