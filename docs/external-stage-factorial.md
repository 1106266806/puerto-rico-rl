# External stage / time factorial 01

Scope: prompt131; successor to completed native-action comparison01, not a
continuation or reinterpretation of it. Rules/core, F21M and Evolver unchanged.

## Repairs under test

Both original engines auto-produce. Candidate restricts ProduceGoods/Pass to
ProduceGoods, including simulated opponents. Both originals choose plantation
kind, so repeated visible crops are deduplicated. TAG auto-accepts Hospice,
University and a Craftsman bonus when available; preserve Competition's optional
benefit/bonus branches. Restore TAG Hacienda(null plantation) action value10/40,
and native build cost+VP weights (Small Market2, Small Warehouse2 as heuristic
costs only). Mayor/storage use the previously qualified native model.

Scope limitation: target core still controls legal maximum loading, production
order, prices and optionality for other policies. TAG v4 offers 5/6/7 loading for
seven corn with empty ships; we do not reproduce its nonstandard underloading.
Native strategy equivalence is not whole-engine/rules equality.

## Qualification

Actual Competition production method and TAG v4 Craftsman/Build/DrawPlantation
execution; actual TAG heuristic comparisons covering role selection, every
building, plantations/quarry, Hacienda, bonus, sales and both shipping paths.
Original one-iteration UCT result must equal observationally instrumented UCT.
Unit restrictions, full random replays, unchanged-core/mask legality, previous
Mayor/storage regression suite, Ruff and mypy. Existing native Job lifecycle
qualification inherited only for unchanged helper/runtime bytes. Actual new
entry-point high-budget complete games must pass before counted dispatch.

## Primary fixed population: 16 games

Two seeds9500300/9500301. Each seed has four cells for each target algorithm:
current vs repaired adaptation, crossed with0.3 vs1.2 seconds per complete
semantic decision. Search depth40 throughout primary cells. Exactly ONE target
changes per game; other search player stays current native-Mayor/storage
adaptation,0.3 seconds,depth40. F21M s0M u64 and Evolver row6 fixed.
Seat order LABELS=(F21M,Evolver,Competition,TAG), rotated once for second seed.
Policy RNG: Competition=seed+1,TAG=seed+2,Evolver=seed mod2**24.

Indices0..15: block=index//4; replicate=block//2,target=block%2; cell=index%4.
First-seed cell order=(current,.3),(repaired,1.2),(current,1.2),(repaired,.3);
second-seed order reversed. Full schedule is asserted by a unit test.
No cherry-picking seeds/cells or mixing qualification games with scores.

## Supplemental fixed population: 2 games

Indices16/17 repeat primary TAG repaired/1.2-second cells5/14, changing ONLY
TAG target rollout/tree depth from40 to100 (original TAG smoke config depth).
Other search player remains depth40. Report separately, not a 3-factor factorial.

## Metrics and inference

Per target and seed: score, score margin to fixed Evolver, rank and win credit.
Compute paired adaptation effects at each budget and budget effects within each
adaptation; show both seeds, not only averages. Record actual semantic decision
time, total game time, UCT iteration/rollout count, terminal rollout fraction and
mean rounds traversed. TAG clone handles are a cost proxy, NOT iteration counts.
All timing includes boundary overhead; forced actions use no search; an
indivisible rollout may overrun. Equal allowance is not identical realized time.
Two seed blocks remain descriptive; no confidence/strong-expert/promotion claim.

## Execution identity / window

User confirmed available until at least17:00 on2026-10-30. Compute cutoff16:50
+08:00; report, backup and exit by17:00. At most one CPU process, Torch/BLAS1,
no GPU. Native Job ceiling420sec/game; dispatch only if ceiling+10sec fits.
No automatic retries on unknown failures. Completed accepted receipts persist;
timeout/identity/backup failures stop subsequent dispatch and preserve evidence.

Engineering indices1/5, separate seed9600300, high1.2-second candidate, one
complete game for each target; excluded from scientific scores. Before these,
local code/tests/protocol commit and freeze/source equality required. Push is
independent. SHA-check all inherited primary/backup assets, restore/recheck new
source and Java classes, verify each scored replay and scores again in parent.
Add fixed config/seed/seat/condition identity checks before accepting receipts.

Primary D:/PuertoRicoArtifacts/EXTERNAL_STAGE_FACTORIAL_01; backup
C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_STAGE_FACTORIAL_01.
Use shared experiment_ops native guard, kernel lock, immutable publish and
copy_verified. Each result, replay and receipt backed up before next dispatch.
Preserve old configs/results/source files. No change to another training job.
