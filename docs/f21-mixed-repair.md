# F21_MIXED_REPAIR_01

This independent short-course experiment forks the three Report158 A update-512 endpoints,
including complete Adam, into paired C (Strategic only) and M (two Strategic lanes, one M2,
one original expert E lane). Both reinitialize paired new environment/random streams. It does
not claim seamless continuation of the parent's active episodes. Four lanes times512 learner
decisions preserve the original PPO batch2048, giving exact learner-sample weights50/25/25.

Each path adds64 updates; six paths add384 updates/786432 samples. The only treatment is
opponent course; LR3e-4, terminal_rank, PPO, network and schemas remain fixed. Each lane rotates
the learner through all four seats and M2 cycles all six opponent permutations after four-seat
cycles. Entire-game policy identities remain fixed. Snapshots contain complete model, Adam,
all RNG, live environments/opponents, lane/course/seat/permutation/sample cursors and ancestry.

Ten fixed models (F21, three A parents, three C and three M endpoints) play four tables:
M2=Strategic/SLD_v3/QB_v3; E=SLD_v3/QB_v3/HHE_v3; S=Strategic*3;
U=Strategic/QB_v3/HHE_v3 (not in either training course).
DEV6 and HOLDOUT24 new seeds per table give960+3840 games/1200 four-seat transactions.
The first6 HOLDOUT seeds across all models/tables/seats give960 exact replays separately.
M2/U six orders occur4 times each in HOLDOUT. Old seeds/results are not pooled into new tests.

Positive rank gain is reference minus candidate rank. Primary repair requires M/C and M/A
M2 gain>=0.10 with95% lower bound>0, at least2/3 positive paired M/C replicates and none<-0.10.
Retention requires both lower rank gain>-0.10 and lower first-place gain>-0.05:
M2 versus F21; E versus F21 and paired A; S versus C and paired A. All must pass for bounded
repair success. U contrasts and all other metrics remain secondary. Bootstrap10000, RNG2026102903,
crossed three parent training pairs and24 game-seed blocks, four seats per block, shared draws,
linear95% quantiles. Integer/Fraction means and independent weighted-bootstrap/quantile audits.

CLI: `python -m f21_mixed_repair preflight|qualify|run|status --manifest PATH --sha256 SHA`.
Qualification validates both courses/all three parents with continuous9, clean4+5 and genuine
Sol-repaired4+5 paths, exact update8 state, ninth batch and ninth actual gradient update. It also
uses384 evaluation/replay games, real commit-boundary interruptions and original repair validators.
All qualification work is separate from formal updates and games. Old291 sources stay byte-identical.

Sol/xhigh must be verified from the actual chat bounded16MiB tail; absent service tier is only
a default interpretation. One primary agent, no heartbeat/subagents. Engineering repair inherits
same-root counts (max10), original validation, complete-state/exit proof and reliable local Git
commit/freeze;90min is a risk warning. No hot edits to frozen dependencies or scientific changes.

Absolute Beijing2026-10-29 cutoffs:07:30 network/model repair,07:45 all computation,08:00 content,
08:10 writers,08:20 external exit witness,08:30 all native processes exited. At most2 compute
workers with1 Torch thread; init<=300s, unit<=900s plus reclamation reserve. Incomplete work stays
INCOMPLETE without reducing the frozen budget or selecting an earlier endpoint. New training or
promotion never starts automatically. Local commit is the code gate; bounded normal push at most
twice is independent. Model/raw receipts use verified separate local copies, not GitHub backup or
proven physical-device independence. Final writer cannot attest its own exit.
