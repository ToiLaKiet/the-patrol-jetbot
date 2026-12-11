"""Contract for localization against the ordered nodes of a topological map."""

from abc import ABC, abstractmethod

import numpy as np


class Localizer(ABC):
    """Implementations expose map_paths in the same order as posterior entries."""

    @abstractmethod
    def localize(self, frame):
        """Update once per BGR observation; return a new probability vector [N]."""
        raise NotImplementedError

    def warmup(self, frame):
        """Optionally initialize inference without updating localization state."""


def validate_posterior(values, map_size):
    posterior = np.asarray(values, dtype=np.float64)
    if (posterior.shape != (map_size,) or not np.isfinite(posterior).all()
            or (posterior < 0).any() or (posterior > 1).any()
            or not np.isclose(posterior.sum(), 1.0, rtol=0, atol=1e-6)):
        raise ValueError("Localizer phải trả posterior [số node], hữu hạn, không âm và tổng bằng 1.")
    return posterior.copy()
