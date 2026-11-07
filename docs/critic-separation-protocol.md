# Critic separation 01 — frozen execution specification

Authorization: prompt168, user PLEASE IMPLEMENT the full chat plan. This is execution,
not the earlier planning-only sentence copied inside the approved plan. Task
EXPERT_POOL_CRITIC_SEPARATION_01; window CRITIC_20261107_20261109_0830.
Sol6.1/xhigh, single primary; no automatic Astra/model/subagent handoff.

## Scientific identity

S/D each start from all three original P0/P1/P2 weights registered in the sealed objective
run, checked against the identical generalist registry. Fresh empty Adam and fresh paired
environment/RNG streams. Shared C1M ancestry is explicit. Never use objective A/B/C endpoints.
S: original MLP shared encoder/policy/value. D: same actor plus a deepcopy of the parent
encoder for value; same initial logits/V, no shared storage or extra training RNG draws.
Metadata binds critic_layout, parent SHA, parameter layout/order; strict checkpoint loading.
Both networks use the unchanged player-visible observation/action contract; no hidden critic.

Original FP32 PPO: terminal_rank only; gamma1, semantic lambda.95/internal lambda1;
Adam3e-4/betas(.9,.999)/eps1e-5/weight_decay0;2048 learner rows,4epochs,batch256,clip.2.
value_loss=.5*MSE; total=policy+.5*value_loss-.01*entropy. Original all-row advantage
normalization/denominators/forced rows and whole-model grad clip.5 remain. D has extra
training parameters, unchanged actor capacity; shared clipping retains scalar norm coupling.
No BC, shaping, teacher, snapshots, curriculum or opponent changes.

32-game schedule strong/history/mixed_e/current/old_m/history/mixed/current, four seats
each. TrainE=E6/E1973/E1996/E1910; M=s0M/s1M/s2M; P0/P1/P2/Strategic/Random as original.
25% started games contain trainE; current/history use frozen oldP and pool_version0.
One learner/two workers/four environments, GPU FP32 learner and CPU frozen opponents;
update then parent0/1/2 then S/D rotation. Exactly128 updates each,768 total/1572864 rows.
Report semantic commits/nonforced/completed/in-flight counts separately. No mid selection.

## Diagnostics

Every update: decision-kind forced/nonforced rows, semantic commits, optimization rows;
optimization-row-weighted actor/value/entropy/KL/clip; raw/normalized advantage,TD residual,
target,oldV mean/std/min/max. Completed-game reward/distribution/opponents described by
completion update, not a frozen policy learning curve.
Every update first minibatch: S encoder actor/weighted-value norms/dot/cosine; D value
gradient into actor must be zero, cross-space cosine N/A. Whole-model pre/post clipping
and actual Adam actor displacement alignment -dot(g_actor,delta)/(norms), N/A if zero.
No extra optimizer step,RNG draw or minibatch permutation. Diagnostics ON/OFF full next
update must match. Geometry is local/descriptive, not causal proof.

Initial P0/P1/P2 sample D1/D2/D3/D7,4 scenes/4 seats=192; these are the same receipts as
the mandatory final oldP sample baseline, executed early once. At64 six policies same
sample scenes=384 additional. At128 six-policy sample=384 reused sensitivity. Same scene
seeds/seat grouping throughout. Calibration uses each frozen policy's own full terminal R;
first semantic state per game/kind/stage1-6/7-12/13+. Bias,MAE,RMSE,EV=1-var(R-V)/var(R);
var(R)<1e-12 means EV N/A. Report cell counts and distribution shifts.
Fixed public probes from initial parents: each parent/kind/stage up to32 nonforced states,
identity-SHA order, no RNG. At0/32/64/128 parent-relative KL, S/D symmetric KL,top1 drift,
entropy/log(nlegal); missing cells absent, not zero. OldP returns never label new-policy V.

All formal eval trajectories: per-round cash balances/income sources/build spend/effective
production/population/idle capacity; role availability; legal building offers and Pass;
positive-cash sale offers/Pass and subsequent same-good sell/ship/discard over two rounds;
first legal large-building offer/purchase/occupation/terminal occupation/bonus; VP/building
points/large bonus/round count/end trigger. Legality/catalog/prices come from core. Goods
are fungible and no counterfactual barrel ownership or compulsory large-building strategy
is inferred. These are diagnostics only, not reward or admission inputs.

## Evaluation and gates

H_role: only choose_role samples, all other choices argmax. D1-D8 original combinations;
D2=32 scenes*4 seats, others8*4;6new+3P+E6+Strategic=3872. sample/argmax9neural conditions,
D1/D2/D3/D7 4*4 each=1152. Midpoint384. Unique DEV5408, not5600; initial192 already counted.
DEV E59/E469, TEST E1611/E1239 never train. New task namespace; existing DEV is developmental.
Rank gain=baseline rank-candidate rank, win shares joint first. Macro three equal families:
(D1,D2)/(D3,D4)/(D5,D6,D7,D8), equal within family.10000 paired stratified bootstrap;
four-seat scene blocks kept whole, parents/conditions synchronously resampled. Shared-parent
uncertainty does not cover independent mother selection. Independent arithmetic tolerance1e-12.

One primary mechanism D-S: gain>=.10,all3parent gains>0,95% CI lower>0;every family andD2
point gain>=-.10. All required. Gradient/calibration/economy never replace this outcome.
Practical S/D vsP: two-candidate97.5%CI lower>0,macro>=.10/all3positive;D2>=.20/all3positive,
win gain>=.05;family and sample/argmax four-table focus plus focal D2 point gains>=-.10.
Guardrails are not statistical noninferiority. Eligible selection: worst family rank then
macro rank then S/D,1e-12 numerical ties,keep all3parents. No eligible -> no TEST inference.
TEST: chosen3+P3+E6, X1 64scenes*4/X2,X3 32*4=3584; total science eval max8992.
Confirm overall3table gain>=.10/95%lower>0/all3parentspositive;pureE>=.20/95%lower>0/win+.05;
X2/X3 point gain>=-.10. No tuning from TEST, no automatic promotion/deployment/main merge.

## Qualification, recovery and safety

Per6runs: uninterrupted1update; collection137 interruption F restore to finish1; optimization7
interruption rollback to preupdate F restore and finish1; diagnosticsOFF1. S each3 also
oldB-math equivalent1. Planned27 complete qualification updates; rolled-back minibatches,
failures and repeated attempts separate. Production initialization is always fresh train
domain. Strict discrete/type/counter equality and FP32 atol=rtol1e-5.
Per-run factory pi/V,parentSHA,emptyAdam,RNG; D parameter/gradient isolation;gamma/lambda,
terminal/bootstrap,forced masks,ties,hidden perturbation. True Mayor/storage nonzero cursors.
Small final-entry Q: one parent,S/D two updates each,main/sensitivity/midpoint/read analysis,
backup/restore/exit; real TEST excluded, selection branches use synthetic fixtures.
Native duplicate lock,timeout,clock shift,atomic crash,missing/bad fields/types/SHA,old restore
token/receipt gaps tested via frozen reusable validators plus new study-specific tests.
Relevant pytest,Ruff,mypy and real entry qualification required, counts not production.

Checkpoint every update: actor/critic/Adam,preupdate phase/RNG,Python/NumPy/TorchCPU/CUDA,
4envs/all typed opponent state/RNG,in-flight games,cursors/partial rollout,episode bindings,
sample/update/eval/diagnostic cursors,source/input/window/parent receipt identity. D/F independent
files SHA before receipt publication. Recovery receipt binds next task/cursor and is single-use.
Preserve corrupt/uncommitted/old evidence; no guessed recovery values. Endpoint F cold restore
six128states adds0updates/samples and does not prove an additional next update.

Local verified commit+frozen dependency closure+actual D/F input/cold recovery is admission.
Normal remote push retries once then PUSH_PENDING; network and full-estimate never veto
otherwise authorized safe work. No scientific hot patch. Sol schema2 per-root10attempts,
inherited counts/time/failures,90min risk-only; full original validation+commit+restore before
continuation. Scientific ambiguity/unknown numerical root/unrecoverable state/protection
failure -> stop affected dispatch and manual Astra materials. No model switching.

TreeRAM<=6GiB/systemfree>=6GiB;CUDA allocated/peak<=4GiB/free>=1.5GiB;C/D/F>=15/30/15GiB.
Start/restart headroom max(11.25GiB,6GiB+ceil(observed tree peak/.25GiB)*.25GiB),two readings
30s apart. No batch/device/env-count changes. Bounded train600s/eval4seat300s/coldQ900s plus
atleast120s save/reclaim; calibrate higher reserve before production if needed. No full-time
estimate veto. Only next indivisible safe unit admission, no sample/seed/gate reduction.

Same-chat30min heartbeat fromqualification,real Sol/xhigh/config/manual/actual scheduled
evidence separated; unique driver; native Job/resources/deadlines independent of model.
Healthy unchanged silent; pending failure cannot be bypassed. Archive report/inventory/Git
and independent last-writer exit before stopping heartbeat. No self-certified writer exit.
Main D:/PuertoRicoArtifacts/EXPERT_POOL_CRITIC_SEPARATION_01; backup actualF same task root.
Beijing2026-11-09: repair07:00/science07:30/report08:00/writeGit08:10/witness08:20/allExit08:30.
Partial at deadline preserves exact cursor/failed history, no automatic new window.
