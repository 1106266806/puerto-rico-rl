import unittest

from control import floor
from experiment_ops.memory import PoolMonitor
from review import replay
from statistics_br import bootstrap, effects, np
from study import Resource

from land_ops import G, get, raw, read, sha, unpack
from unit import fetch, schedule, tasks


class Tests(unittest.TestCase):
    def test_schedule(self):
        s = schedule()
        self.assertEqual(s, get("schedule.json"))
        self.assertEqual(len(set(get("inputs.json")["train"])), 1200)
        for j in range(1, 4):
            for t in range(32):
                g, a = [tasks(["train", j, t, b, "same"]) for b in "GS"]
                self.assertEqual([x[0] for x in g], [x[0] for x in a])
                self.assertEqual([x[0]["seat"] for x in g], list(range(4)) * 4)
            for t in range(64):
                z = tasks(["eval", j, t, "E", ["old", "g", "s"]])
                self.assertEqual(len(z), 24)
                for i in range(4):
                    self.assertEqual(len(set(v[0]["seed"] for v in z[i * 6 : i * 6 + 6])), 1)

    def test_statistic(self):
        x = np.zeros((3, 4, 64, 6))
        x[:, :, :, :] = [0.1, 0.1, 0.2, 0.3, 0.5, 0.4]
        m = effects(bootstrap(x, 200))
        for k, y in [("Q", 0.3), ("C", 0.1), ("difference", 0.2)]:
            np.testing.assert_allclose(m[k], y)

    def test_memory(self):
        for phase in ["train", "eval"]:
            q = Resource(phase)
            self.assertEqual([q.choose(x) for x in [5.9, 6, 8, 10, 12]], [0, 1, 3, 5, 9])
            self.assertEqual(floor(1, 2.02), 6.25)
            for a, b in zip([1, 3, 5, 7], [3, 5, 7, 9], strict=True):
                q.w = a
                m = PoolMonitor(a, q.picks(), 0)
                for t in range(301):
                    q.action = m.observe(t, 15 * G, extra_bytes=0, upgrade_bytes=7 * G)
                    self.assertEqual(q.choose(15), a if t < 300 else b)
                q.w = b
                m = PoolMonitor(b, q.picks(), 0)
                for t in range(6):
                    q.action = m.observe(t, int(4.9 * G), extra_bytes=0, upgrade_bytes=7 * G)
                self.assertEqual(q.choose(15), a)
            for x, act in [(3.99, "stop"), (4.49, "down"), (5.1, "keep")]:
                self.assertEqual(
                    PoolMonitor(3, q.picks(), 0)
                    .observe(0, int(x * G), extra_bytes=0, upgrade_bytes=None)
                    .action,
                    act,
                )

    def test_actual(self):
        for a in "GS":
            v = fetch("check/1/" + a)
            m = unpack(raw(v["model"]))
            self.assertFalse(m["bonus"])
            self.assertEqual(m["objective"], "share")
            self.assertEqual(m["steps"], 18916 + v["report"]["steps"])
            self.assertEqual(len(m["optimizer"]["param_groups"]), 2)
            for g in v["games"]:
                self.assertEqual(g["reward"], replay(g)["share"])
        for g in fetch("compare/1")["games"]:
            replay(g)

    def test_interrupt(self):
        self.assertEqual(get("fault/partial.ok")["rc"], 73)
        self.assertEqual(get("fault/partial.ref")["sha"], sha(read("fault/partial.gz")))
        self.assertTrue(get("tree.json")["empty"])


if __name__ == "__main__":
    unittest.main()
