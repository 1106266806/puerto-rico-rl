# F32: fixed parent-state rehearsal from five F31-U endpoints

Implementation and engineering validation only have been requested. No production
window or automation is created by this task. The requested execution agent is
GPT-6.1 Sol / xhigh. A later explicit invocation must supply a timezone-aware
72-hour deadline; creating that new F32 window never extends F31.

## Frozen scientific contract

Protocol: `stage_f32_frozen_state_rehearsal_v1`. Five paired starts are all five
F31-U endpoints, each with its complete Adam, 2,872,864 cumulative samples and
1,409 updates. Each start forks U/K/T. Model and Adam are inherited, while RNG,
active games, opponents and curriculum counters are reset to new paired seeds.
Subsequent recovery restores the complete new experiment state. Teacher remains
the original F21 parent, 2,348,576 samples / 1,153 updates.

U adds 0.10 * current-rollout forward KL(parent||learner); K adds 0.20 * the same
KL; T adds 0.10 * current KL plus 0.10 * fixed-bank KL. Temperature 1, all decision
kinds equal, no coefficient normalization, no second beta, extra role entropy 0.
The three arms retain the original reward/schema/network/PPO config, lr 0.000075,
20% original frozen pool and curriculum. Auxiliary and PPO loss share one
backward, gradient clipping and Adam step. Shared value features may also change.
K/T nominal coefficient sums match; gradient magnitudes need not match.

For each replicate, parent-only visible-state collection covers all 22 original
retention tables: FORMAL 8 seeds/704 games, PILOT 2/176, PROBE 2/176. Total is
4,400 rehearsal games and 880 probe games, committed in 1,320 four-seat shards.
Banks contain encoded visible observations, legal masks, frozen parent legal
log-probabilities and game/kind/action provenance, never hidden debug state.
Hierarchical sampling is table/game/row equal, 2,048 rows per complete update,
reused across four PPO epochs. Its independent stateless seed/update schedule is
bound in checkpoint identity. Rehearsal is not PPO rollout/return/advantage data.
New splits and all historical used/reserved seeds are excluded by arithmetic
progression scanning. Historical F29/F31 data remain design context only.

Fifteen pilot routes each run 32,768 samples (491,520 / 240 updates); formal routes
restart from old starts and each add 262,144 (3,932,160 / 1,920 updates). Final
cumulative counters are 3,135,008 / 1,537. Four 65,536-sample all-route barriers
preserve 60 milestones. Four workers, one Torch thread each, waves 4/4/4/3.
Calibration uses PARENT/START_s0/s0U/s0K/s0T x 28 x 6 = 840 shards/3,360 games.
Formal PARENT + 5 starts + 15 ends x 28 x 48 = 28,224 shards/112,896 games,
tensor (21,28,48,4). No partial outcome inspection or endpoint selection.

Nine contrasts are T-U, T-K, K-U and each arm against paired START and PARENT.
Seats are paired then averaged; tables equal; five lineages and 48 evaluation
seeds crossed-bootstrap 10,000 times / seed30032. T-U retention >=.10, T-K>=.05,
both with 97.5% two-sided CI lower>0, >=4/5 positive and all >=-.10. Further 95%
guards require T-START retention>=.05/lower>0; T-U and T-START pool lower>=-.10;
T-PARENT pool>=.10/lower>0; six original guards vs PARENT and START rank lower>=-.10
and first-place lower>=-.03; all28 T-PARENT rank points>=-.10 and macro lower>=0.
Absolute endpoint CIs resample evaluation seeds only. Every criterion must pass
for a follow-up candidate; promotion always NOT_AUTHORIZED.

## Lifecycle, validation and independently committed stages

G1/G5 include the full suite/static/types/replay and real INSTRUMENT path: all15
routes two complete updates, checkpoint loading, four-table/two-seed 168-shard
evaluation, mechanism and independent synthetic full-shape audit. Instrument
bank games and 61,440 learner samples/30 updates are separately accounted.
Real five-start Adam/weight identity, U numerical equivalence, bank RNG isolation,
same/cross-process recovery, missing/duplicate data and native identity/deadline
failure cases are required. Historical validation PASS cannot substitute for F32.

Stages commit separately: visible banks, endpoints, evaluation, G5, statistics,
mechanism, independent audit, final. New probe states inspect 0/65,536/131,072/
262,144 additional samples after full evaluation, without new games/updates.
Strict readonly loading uses temporary in-memory Adam and preserves RNG/config
checks. Failed postprocessing preserves completed stage receipts; a separate
verified repair can reuse artifacts without restarting scientific controllers.

The 72-hour wall clock is fixed at first authorized invocation. Engineering is
capped at six hours; first normal G1 failure permits one <=90-minute repair only
before production/freeze, with original failure evidence and real admission.
Training estimate=max(four-wave pilot*8,28101.530239105225*.75).
Evaluation=max(calibration extrapolation,slowest-table projection,
52683.15531320358*21/11). Both use1.25 safety. G5 reserve=max(9000,1.25*actual G1
complete command seconds), mechanism/statistics reserve3600. Budget frozen once
after calibration; if complete scale does not fit, PAUSED delivery, no shrink,
re-estimation, new window or automatic extension.

Hard stop D: production/G5/mechanism/stats D-90min; all computation/audit D-60min;
new network D-15min; delivery D-5min; reap D-1min; all exit D. Phase dispatch stops
900 seconds early; initialization300 and complete-update/four-seat task900;
request/lease/receipt enforce the same deadline. Independent native-tick watchdog
is separate from optional30-minute quiet monitoring. All processes including
writers/watchdogs must actually exit before independent postcheck permits sleep.

## Invocation and delivery

Production is not launched by importing modules, status, tests or this document.
First production engineering admission: `python scripts/train_stage_f32.py --mode
preflight --stop-at <explicit-BJT-T0-plus-72h>`. After source blob/local commit
verification, `--mode all` uses that existing immutable window. Status is read-only.
No auto monitor is installed by this implementation task. Future monitoring stays
quiet except stage changes, failure, completion or required operation.

After native closure, `scripts/f32_delivery.py` provides verify/report/backup/
deliver/postcheck modes. Only a new max+1 report is staged. Ordinary push is at
most two30-second attempts; PUSH_PENDING does not stop authorized computation.
Code/report commits are remote-backup evidence; raw banks/models/results are local
ignored artifacts. Main/Tag/H1, historical files and old PAUSED monitors remain
protected. Prompt and Report have independent sequences and are never overwritten.

Maintenance commands use scripts/f32_maintenance.py with explicit purpose and seconds.
Its watchdog owns a suspended command, assigns it to a private kill-on-close
Windows job before resuming, and verifies zero active job processes. Report/backup/
delivery wrappers must exit before direct f32_delivery.py postcheck. The INSTRUMENT
postcheck executes actual report/writer/exit I/O in ignored files, without Git or
a production report. Conclusions are conditional on all five preselected U
lineages, not a fresh from-parent prevention experiment.
