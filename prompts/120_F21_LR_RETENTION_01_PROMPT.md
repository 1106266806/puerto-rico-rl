User approved implementation of F21 learning-rate retention plan, 2026-10-28.

# F21_LR_RETENTION_01 execution specification

Authorized 2026-10-28: implement, qualify, then run the agreed independent experiment only after admission.
Single actual GPT-6.1 Sol/xhigh main chat; absent service_tier means default interpretation only.
No F36/F45 model, F55 endpoint, historical strategy pool, reward/engine/schema modification, promotion or heartbeat.

## Frozen scientific question

Starting parent is the original F21 checkpoint SHA256
580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349.
Strictly load its original PPO configuration and complete Adam, then construct the new experiment.
A uses 3e-4 and B uses 1e-4; actual optimizer groups and config must agree.
Three paired training seeds; each of six paths commits 512 updates of 2048 learner samples.
Total formal budget: 3072 updates / 6291456 samples. Both arms use the same fixed Strategic curriculum,
one learner seat and three independent seat policies, with learner rotation from the original collector.
All other PPO, network, entropy, terminal_rank, action/observation and rules settings remain identical.
This is a new warm-start experiment; original environment/RNG trajectories are not resumed.

Only final update512 endpoints are evaluated, alongside unchanged F21: seven models, two tables.
Strategic table: three Strategic policies. Expert table: SLD_v3/QB_v3/HHE_v3 in frozen relative order.
DEV8 seeds yields448 games; HOLDOUT128 seeds yields7168 games; four focal seats are one paired block.
Replay every model/table/seat for first8 HOLDOUT seeds:448 games. New seeds are disjoint from prior OPS evaluation.
DEV cannot select checkpoints or change the protocol. HOLDOUT is interpreted once, after complete integrity verification.

Primary effect is mean rank(A)-mean rank(B) on Strategic. Required point estimate>=0.10 and CI95 lower>0;
at least2/3 training pairs positive and no pair below-0.10. Expert retention for B vs A and B vs F21:
rank-gain CI lower>-0.10 and joint-first-rate gain CI lower>-0.05. All must pass for method-positive signal.
Report A/F21 and B/F21 separately; B>A does not imply improvement over F21. Equal-table, score-margin,
and seat results are secondary. Bootstrap10000, RNG2026102901, linear95, crossed training/evaluation-seed
resampling with four-seat blocks. Independent weighted-sum bootstrap, Fraction means and linear quantile audits.
Three training seeds give limited evidence; promotion_status remains NOT_AUTHORIZED.

## Execution and qualification

CLI: python -X utf8 -B -m f21_lr_retention preflight|qualify|run|status --manifest M --sha256 LITERAL.
Manifest explicitly pins all source dependencies, inputs, scientific protocol, local commit and absolute deadlines.
Independent roots D:/PuertoRicoArtifacts/F21_LR_RETENTION_01 and
C:/Users/Lenovo/PuertoRicoArtifactBackup/F21_LR_RETENTION_01; byte/inode checks prove two local copies,
not physical-device independence. Every update keeps full model/Adam/RNG/active environments/opponent state,
episode/sample/update cursors, metrics and content-addressed backup receipt. Uncommitted attempts remain evidence.
Resume verifies the entire receipt chain and both copies of the head; final verification reads every payload.

Two workers maximum, one Torch thread each. Original collector/PPO implementation is reused without edits.
New Strategic seat adapter and state serialization must pass actual continuous9 vs normal4+5 vs repaired4+5
for both arms and all3 qualification seeds, including exact actual ninth rollout and gradient update.
Qualification162 committed updates/331776 samples plus explicitly listed fault-boundary units are separate from formal.
Real main-chat diagnosis/edit/response is required; missing response remains waiting until network cutoff.
Support files are isolated from scientific imports. Original gates and scientific states are protected/pinned.
Same-root attempts and elapsed intervals inherit real prior history; synthetic Report157 preset counters are separate.
Per-root ten attempts;90min only risk notice. Unknown numerical/identity/scientific/safety impact requires preserved review.

Production updates rotate fair blocks of4 across six paths. Private kill-on-close native Jobs protect each unit;
nested observer/driver service envelopes protect the entire tree. Unit<=900sec including initialization<=300;
wall and monotonic limits plus30sec reclamation reserve. No second driver or terminal reopening.
All required production qualification, changed regressions, formatter/Ruff/target mypy and reliable local Git commit
must pass before admission. Ordinary push is separate and bounded, retry at most once.

## Fixed shutdown and delivery

All deadlines 2026-10-29 Beijing:07:30 no new network/model repair;07:45 all scientific/engineering compute stopped;
08:00 content;08:10 writers;08:20 observer/external proof target;08:30 every owned native process exited.
No estimate alone stops healthy work. No unit dispatch without its full lease and reclamation reserve.
Incomplete work remains INCOMPLETE with original checkpoint and counters; samples/audits/thresholds never shrink.
Closeout uses experiment_ops inspect/seal/archive/verify-exit, complete old+new scopes and independent last-writer
host exit receipt. Scientific/execution/backup/safety states remain separate. Main/tags and33 original Prompts stay intact.
