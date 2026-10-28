# F21_MIXED_ROBUSTNESS_01

Evaluation only. F21 and all six fixed update512 endpoints from Report158 are immutable inputs.
No training, optimizer step, checkpoint selection, promotion or automatic following window.

Seven models; E=(SLD_v3,QB_v3,HHE_v3), S=(Strategic,Strategic,Strategic),
M1=(Strategic,Strategic,Random), M2=(Strategic,SLD_v3,QB_v3),
M3=(Strategic,HHE_v3,Random). E preserves original relative expert order; focal rotates four seats.
New mixed tables use labelled-slot permutations index%6: HOLDOUT90 balances every order15 times,
with the three distinct M1 orders30 times each. Each bot stays fixed for the game.
RandomBot samples only legal actions from an explicit private seed excluding model identity.
New game domains: qualification11e12, DEV12e12, HOLDOUT13e12 plus index; old seed manifests audited.

DEV6/HOLDOUT90 per table:840/12600 games,3360 four-seat transactions. Replay first6 HOLDOUT seeds,
all models/tables/seats:840 games. Qualification F21/s0A/s0B five tables six seeds four seats:360 games;
interruption/repeat probes separately counted and never pooled into scientific evaluation.

E completes evaluation, replay and independent numerical verification first, once unsealed.
Its A/F21 inference is priority: rank gain CI95 lower>-0.10 and joint-first gain lower>-0.05.
Failure to establish noninferiority is not proof of degradation. B/F21 is secondary.
Then S/M1/M2/M3 run in balanced seed/model/table blocks. No adaptation to expert or DEV findings.
Primary mixed effect: equal M1/M2/M3 A/F21 rank gain>=0.10 with CI95 lower>0.
Each mixed table must independently pass both retention margins to claim all-three-table retention.
Never let a favorable average erase a weak table. B/F21 and B/A, score margin, seats and worst table
are descriptive secondary results. No claim of universal robustness or human strength.

Bootstrap10000 RNG2026102902 crosses three training pairs and90 evaluation seed blocks, four seats
kept together, common draws across models/tables. Fraction means, weighted-count independent draws
and separate exact linear quantiles audit calculations. Old Report158 viewed HOLDOUT remains separate.

CLI: python -m f21_mixed_robustness preflight|qualify|run|status --manifest PATH --sha256 LITERAL.
Reuses frozen backup-first transactions/native Jobs/revision/closeout; old278 source bytes untouched.
Manifest pins original receipts/payload SHA, all policies, source hashes, task/seed inventory and window.
Same-source tests, backup load, real final-entry repair and crash recovery precede local Git admission.
Real Sol/xhigh main chat handles isolated engineering requests. Per-root ten rounds inherited;
90min is risk only; scientific/identity/state/safety ambiguity preserves evidence for Astra review.

Two compute workers maximum, Torch1 each, init300/unit900 plus30s reclamation reserve.
Deadline Beijing2026-10-29:07:30 new network/model requests stop;07:45 computations stop;
08:00 content;08:10 writers;08:20 external proof;08:30 all owned native identities exited.
Expert partial result may be independently assessed if complete; otherwise full protocol INCOMPLETE.
No sample/table reduction at deadline. Final closeout includes D/C independent-file SHA and external
double Nt/PID4/GetProcessTimes/lock proof after last writer; writer never certifies own death.
