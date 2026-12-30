from control import RETRY, Refused, population, watch
from study import Resource

from land_ops import DIRS, get, native, raw, read, require, save, sha, unpack
from land_review import equal
from unit import exists, fetch


def fake():
    raise Refused("incomplete native Job population")


def validate():
    require(not exists(RETRY + ".ref") and not exists(RETRY + ".done"), "no result")
    rec = next((DIRS[0] / "monitor/train/1/G").glob("013-*.json"))
    report = get(rec.relative_to(DIRS[0]).as_posix())
    require(report["empty"] and report["rc"] is None and report["elapsed"] < 1, "tree")
    h = get("inputs.json")["C"][0]
    for t in range(12):
        v = fetch(f"train/1/G/{t + 1:03}")
        require(v["spec"] == ["train", 1, t, "G", h], "parent")
        h = v["model"]
    require(get(RETRY + ".sent")["spec"] == ["train", 1, 12, "G", h], "resume")
    save(
        "repair/02/plan.json",
        dict(
            unit=RETRY,
            report=report,
            reason=get(RETRY + ".failed"),
            last=h,
            old=sha(read("freeze.json")),
            quota="fault",
            before=56,
            added=40,
            limit=192,
            change="50ms Job snapshot retry with hard RAM/time checks, else fail closed",
        ),
    )
    calls = [0]

    def query():
        calls[0] += 1
        if calls[0] == 1:
            fake()
        return [123]

    require(population(query) == [123], "transient")
    try:
        population(fake)
    except Refused:
        pass
    else:
        raise ValueError("persistent")
    watch("repair02/tree", "testjob", 4, None)
    for phase, k in [("train", "check/1/G"), ("eval", "compare/1")]:
        r = fetch(k)
        v = Resource(phase).submit("fault/job02" + phase, r["spec"])
        require(r["games"] == v["games"], "equivalence")
        if phase == "train":
            equal(unpack(raw(v["model"])), unpack(raw(r["model"])))
    save("repair/02/ok.json", dict(transient=True, persistent="refused", equal=40, tree=True))


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        validate()
