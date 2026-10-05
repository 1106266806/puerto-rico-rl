# F25 pool learning-rate retention

F25 compares three paired repetitions of standard PPO continuation from the
original F21 r0A weights and complete Adam state. Both arms use the frozen F24
20% pool curriculum. R uses 0.0003; L uses 0.000075. Adam moments, counters and
all other options are inherited unchanged. The parent is strictly loaded with
its original configuration before changing only Adam's learning rate. Resumes
reject an incorrect effective configuration or learning rate before loading
weights. Evaluation loads each focal model with its own configuration.

Formal training is fixed at 131,072 new samples per run, with barriers at
65,536 and 131,072. Six independent pilots each take 16,384 samples. Calibration
uses PARENT and the s0R/s0L pilot endpoints across 28 tables and six seeds:
504 atomic four-seat shards. Formal evaluation has seven models, 28 tables and
24 fresh seeds: 4,704 shards / 18,816 games. No partial effect summaries are
read. Frozen P0/P1/P2 retain their original r0A/r1A/r2A identities.

The F24 collector and transaction store are frozen reused components.
`stage_f24_state` is a compatibility storage key, and the collector's F24 marker
is its component serialization format. The outer checkpoint identity and its
internal execution protocol are F25, including effective config hash and LR.
Historical checkpoints cannot resume F25. The unique committed fact remains
`latest.json`; orphan generations never advance samples. RNG is restored after
all model, environment and opponent construction.

The manifest starts before implementation. Evaluation stops by October 6,
2026 11:30 Beijing time, G5 computing by 12:25, and all owned processes by 12:30,
leaving 30 minutes before departure. Dispatch closes 900 seconds before a phase
deadline. The local watchdog checks PID creation identity, retains descendant
registrations and reaps them even when the controller exits unexpectedly.
It does not change system sleep settings. Pause time remains inside the clock.

After implementation, run:

```powershell
python scripts/train_stage_f25.py --mode preflight --workers 4
# Commit and verify frozen execution files locally after G1.
python scripts/train_stage_f25.py --mode all --workers 4
python scripts/train_stage_f25.py --mode pause
# Only after explicit user authorization:
python scripts/train_stage_f25.py --mode all --workers 4 --resume-paused
```

G1 and G5 run full pytest, Ruff, formatting checks, mypy, compileall, ten random
games and two cross-process replays with independent caches. A readable matching
local Git commit is the code backup admission gate. Each push has a 30-second
limit and at most one retry; PUSH_PENDING does not stop authorized computation.
Run files and models are ignored and are not backed up by Git.

The primary outcome is L−R mean rank improvement over the 22 tables excluding
D01/D02/D03/H01/H02/H03. Three repetitions and 24 paired seed means use a shared
10,000-draw crossed bootstrap, seed 25025. A follow-up candidate requires a
primary gain >=0.10 with CI lower >0, at least two positive repetitions and all
>=−0.10, L−PARENT pool gain >=0.10 with lower >0, L−R pool lower >=−0.10,
L−PARENT five control rank lower >=−0.10 and first-rate lower >=−0.03, all 28
rank points >=−0.10 and macro rank lower >=0. Primary-only improvement produces
RETENTION_SIGNAL_WITH_TRADEOFFS; otherwise NO_SUPPORTED_RETENTION_REPAIR.
Non-COMPLETE is NOT_ASSESSED. All evidence is exploratory; D0 is not promoted.

INCOMPLETE, INVALID, NEEDS_HANDOFF and BUDGET_INSUFFICIENT are terminal. PAUSED
requires explicit resume and retains its original clock, seeds and budget.
Completed phase timing is verified rather than rewritten. Reports preserve
unknown time as null and distinguish summed worker activity from wall time.

The full test command loads `tests.training.f25_legacy_compat`. It preserves all
historical tests: two F24 control-plane fixtures run with a ticking fake vintage
wall clock, and the old source inventory fixture checks its authenticated listed
files instead of newly added F25 files. Real elapsed clocks, OS process handles,
F25 clocks and all model tests remain real. Production v2 history validation
checks the pinned whole source manifest and every listed Git blob, without
requiring the repository to contain no additional files.
