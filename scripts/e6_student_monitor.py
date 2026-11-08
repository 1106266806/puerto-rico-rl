"""Native deadline/process monitor bound only to the new E6 window."""

from scripts import e6_student_ops as ops
from scripts import generalist_monitor as original
from scripts.critic_binding import bind


class Journal(original.Journal):
    def append(self, rss, free):
        ops.guard()
        original.original.Journal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


_monitor = bind(original, ops=ops, Journal=Journal)
run, audit = _monitor.run, _monitor.audit
