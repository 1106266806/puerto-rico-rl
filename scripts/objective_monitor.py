"""Original native Job/resource witness, bound to the new deadline and F reserve."""

from scripts import generalist_monitor as old
from scripts import objective_ops as ops
from scripts.objective_binding import bind


class Journal(old.Journal):
    def append(self, rss, free):
        ops.guard()
        old.original.Journal.append(self, rss, free)
        # The inherited monitor raises immediately after this call on a memory trip.
        # Persist that final sample before its exception can leave it in memory.
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


_monitor = bind(old, ops=ops, Journal=Journal)
run = _monitor.run
audit = _monitor.audit
