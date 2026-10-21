"""Preflight short acceptance roots without hiding deliberately deep storage tests."""

from typing import Any

from scripts.f51_context import WORKSPACE


def preflight(stage: str) -> dict[str, Any]:
    if stage not in {"V1", "V2", "TARGETED", "CONTRACT"}:
        raise ValueError("unknown acceptance path stage")
    root = WORKSPACE / "runs/f51t" / stage.lower()
    if root.exists():
        raise FileExistsError("acceptance temporary directory already exists")
    # Pytest currently limits the sanitized test basename to 30 plus its counter.
    # Reserve ten counter digits; exact collection node identities are separately frozen.
    test = root / ("t" * 30 + "9" * 10)
    session = test / ("human-" + "a" * 32)
    journal = session / "journal" / (".00000000.commit.json." + "b" * 32 + ".tmp")
    annotation = session / "annotations" / ("." + "c" * 80 + ".json." + "d" * 32 + ".tmp")
    if len(str(journal)) >= 260:
        raise ValueError(f"short acceptance journal path exceeds bound: {len(str(journal))}")
    root.parent.mkdir(parents=True, exist_ok=True)
    return dict(
        status="PASS",
        stage=stage,
        basetemp=str(root),
        pytest_basename_bound=40,
        session_id_length=38,
        journal_temp_length=len(str(journal)),
        annotation_temp_length=len(str(annotation)),
        annotation_extended_io_required=len(str(annotation)) >= 260,
        deliberate_deep_regressions_required=True,
    )
