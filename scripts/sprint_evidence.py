"""Offline receipt generation, using the sprint_followup native process supervisor."""

from __future__ import annotations

import argparse
import sys

import sprint_core as core
from sprint_core import store

FILES = [
    "scripts/sprint_followup.py",
    "scripts/sprint_evidence.py",
    "prompts/prompt240_CANDIDATE_EXPORT_AND_EVIDENCE.md",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "section",
        choices=[
            "primary",
            "transfer",
            "arena",
            "diagnosis",
            "forecast",
            "ablate",
            "switch",
            "release",
        ],
    )
    label = parser.parse_args().section
    core.setup()
    core.guard(seconds=60)
    sys.path.insert(0, str(core.ROOT / "src"))

    def freeze(extra: list[str]) -> str:
        return core.freeze(
            "evidence/" + label,
            FILES + extra,
            dict(section=label, lock=store.record("selection")["winner"]),
        )

    if label == "diagnosis":
        import sprint_diagnosis as dx

        code = freeze(dx.FILES)
        result = dx.intervention()
        print(result["overall"], flush=True)
    elif label == "forecast":
        import sprint_forecast_transfer as projected

        code = freeze(list(projected.FILES) + ["prompts/prompt243_PROBABILITY_TRANSFER_CHECK.md"])
        result = projected.evaluate()
        for a, obj in result["arms"].items():
            print(a, obj["comparisons"], flush=True)
    elif label == "release":
        import sprint_release as release

        code = freeze(release.FILES)
        result = release.build()
    else:
        import sprint_tables as tables

        code = freeze(tables.arena.FILES + tables.cross.FILES + ["scripts/sprint_tables.py"])
        if label == "primary":
            data, examples, rows = tables.primary()
        else:
            examples = []
            if label == "transfer":
                data, rows = tables.transfer()
            elif label == "arena":
                data, rows = tables.direct()
            else:
                data, rows = tables.additional(label)
        result = dict(data=data, examples=examples, rows=rows)
        print(label, len(rows), "net additional results", flush=True)
    store.record("evidence/" + label, dict(code=code, result=result))
    print(label, "verified", flush=True)


if __name__ == "__main__":
    main()
