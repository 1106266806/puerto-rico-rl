"""Bounded fresh native queries. Never use a partial result or an earlier sample."""

import time

from experiment_ops.core import Refused
from experiment_ops.native import Job as Base


class Job(Base):
    def pids(self) -> list[int]:
        end = time.monotonic() + 0.012
        for attempt in range(4):
            try:
                return super().pids()
            except Refused as error:
                if (
                    str(error) != "incomplete native Job population"
                    or attempt == 3
                    or time.monotonic() >= end
                ):
                    raise
                time.sleep(0.001)
        raise Refused("incomplete native Job population")
