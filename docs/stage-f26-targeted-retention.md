# F26 targeted retention over fixed F25 low-learning-rate endpoints

Protocol `stage_f26_low_lr_targeted_retention_v1`. No training or optimizer
updates. All three full F25 L endpoints and original F21 r0A are frozen. Models
use their original strict configs; only focal E changes, historical opponents
retain their identities. Six tables are the original five controls plus X01,
selected from F25 evidence. This is a targeted follow-up, not a 28-table or
R-versus-L pool noninferiority claim.

The new manifest counts all engineering and delivery time. Absolute stop is
2026-10-06 13:00 Asia/Shanghai: confirmation finishes by12:00, last dispatch11:45,
validation by12:50, watchdog last reclamation12:59. No extension on resume.

Run preflight, then freeze and locally commit execution files. Verify the local
commit before running all. GitHub push failure is recorded independently and
does not block authorized computation. Historical 33 untracked files remain.

```powershell
python scripts/evaluate_stage_f26.py --mode preflight --workers 4
python scripts/evaluate_stage_f26.py --mode all --workers 4
python scripts/evaluate_stage_f26.py --mode status
python scripts/evaluate_stage_f26.py --mode pause
python scripts/evaluate_stage_f26.py --mode all --workers 4 --resume-paused
```

All execution modes share lock and stage guards. Status is read-only; pause
only persists a unique request. Safe pause requires draining and process/lock
verification. Unknown exit, corrupt committed results and identity conflicts
stop the experiment. Fault-worker hooks exist solely for INSTRUMENT identities
and cannot enter the experiment splits. Real workers use the established
STARTING/IDLE/BUSY/RETIRED lifecycle, 300-second startup and900-second leases.

Fixed replay: eight cases (four models ×M2_SSS/X01, first used F25 evaluation
seed), each same-process and cross-process,64 games. New calibration has96
shards/384 games; confirmation1536/6144. New seeds scan from340000000 and exclude
all authenticated actual/reserved historical spaces. Complete timing evidence
and frozen1.25 safety factor plus900-second drain margin are required.

G1/G5 run all tests with the unchanged historical F25 compatibility plugin,
Ruff, format, mypy, compileall, random10 games and cross-process replay2 seeds,
using separate f26_g1/g5 caches. Cached PASS binds actual source, complete
commands, exit codes and log hashes. Immutable JSON normalizes tuple/list only,
preserves array order and scalar types, and never overwrites differing data.

Only complete new confirmation contributes to statistics: shape(4,6,64,4),
four-seat pairing followed by shared bootstrap over three training repeats and
64 raw seeds (10000 draws, seed26026). Parent reuse is not extra training.
All six rank lower bounds must be≥−0.10 and first-group lower bounds≥−0.03.
Every table must pass for TARGETED_RETENTION_SUPPORTED. Otherwise complete
data yields TARGETED_RETENTION_NOT_ESTABLISHED; incomplete work NOT_ASSESSED.
Intervals are marginal95%, not simultaneous bands. Report uncertain, negative,
and materially negative effects separately. Exclusive/shared first is derived
from the full terminal player ranks, never from the old joint_first flag.

No partial confirmation effects are read. F25 historical conclusions remain
unchanged. No model promotion, main merge, tags, or subsequent automatic run.
Archive full Prompt62 and new Report66; locally commit source and report
separately. Model/results remain ignored artifacts, not Git backups.
