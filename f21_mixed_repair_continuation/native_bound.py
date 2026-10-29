"""Baseline alias for the separately qualified complete-Job observation revision."""

from experiment_ops.native import Job as CompleteJob
from experiment_ops.native import run as run

__all__ = ["CompleteJob", "run"]
