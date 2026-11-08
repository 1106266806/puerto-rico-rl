"""Bind the existing native Job witness exclusively to REV02."""

from scripts import e6_student_monitor as parent
from scripts import e6_student_rev02_ops as ops
from scripts.critic_binding import bind


class Journal(parent.Journal):
    def append(self, rss, free):
        ops.guard()
        parent.original.original.Journal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


_monitor = bind(parent._monitor, ops=ops, Journal=Journal)
run, audit = _monitor.run, _monitor.audit
