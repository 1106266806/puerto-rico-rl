"""Summarize N09 without exposing the local replay corpus."""

import json
from collections import defaultdict

import numpy as np

from final_noon_audit import BACKUP, PRIMARY, ROOT, Path, read


def summarize():
    base = Path("FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY")
    path = base / "noon/summary.json"
    p, q = PRIMARY / path, BACKUP / path
    if p.samefile(q) or p.read_bytes() != q.read_bytes():
        raise ValueError("N09 summary mismatch")
    d = json.loads(q.read_bytes())
    groups = defaultdict(list)
    for t, table in d["by_table"].items():
        delta = []
        for i in range(48):
            data = read(base / "dev" / t / f"seed{i:02d}.json.gz")
            values = []
            for x in data["scenes"]:
                rank = x["A"]["rank"] - x["P"]["rank"]
                values.append(rank)
                changes = [z for z in x["P"]["settler_choices"] if z["changed"]]
                first = x["first_differences"]["P"]
                if changes:
                    z = changes[0]
                    if z["semantic_index"] != first["semantic_index"]:
                        raise ValueError("incorrect first divergence")
                    groups["origin_" + z["evidence"]["original"]["classification"]].append(rank)
                    groups["target_" + z["evidence"]["actual"]["classification"]].append(rank)
                    groups[z["reason"]].append(rank)
                    groups["changed"].append(rank)
                    groups[t].append(rank)
                elif first or rank:
                    raise ValueError("unexplained divergence")
                else:
                    groups["unchanged"].append(rank)
            delta.append(np.mean(values))
        expected = table["contrasts"]["P_minus_A"]["rank_improvement"]
        np.testing.assert_allclose(delta, expected["seed_blocks"])

    def compact(v):
        if isinstance(v, dict):
            return {k: compact(data) for k, data in v.items() if k != "seed_blocks"}
        return v

    result = compact(
        {
            k: d[k]
            for k in (
                "by_table",
                "product_macro",
                "all_table_macro",
                "selection",
                "source_commit",
                "selected_incumbent",
                "bootstrap",
            )
        }
    )
    result["first_change"] = {
        k: dict(
            n=len(x),
            mean=float(np.mean(x)),
            outcomes=[int((np.sign(x) == i).sum()) for i in (1, 0, -1)],
        )
        for k, x in groups.items()
    }
    return result


if __name__ == "__main__":
    value = summarize()
    (ROOT / "reports/evidence/report296_settler.json").write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(value["first_change"])
