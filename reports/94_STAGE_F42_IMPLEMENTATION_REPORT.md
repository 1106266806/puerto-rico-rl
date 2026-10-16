# F42 implementation checkpoint

Implementation is in progress. Full G1/G5 and offline evidence are not yet complete.
The final numbered report and external native exit proof control completion.

Core changes: legal-only greedy diagnostic, seed-cluster descriptive statistics,
independent weighted/bootstrap and Python probability audit, explicit F42 instrument
context and native snapshot/Job supervision. No game rule, reward or schema change.

Actual Prompt: prompts/85_STAGE_F42_OFFLINE_RETENTION_AUDIT_PROMPT.md.

## Pre-G1 actual checks

- First focused F42 suite: 49 PASS in 7.62 seconds.
- Combined F42/F39/F41 compatibility suite: 116 PASS in 35.94 seconds.
- A directed run exposed two old test seed paths still naming the prior engineering root;
  only their engineering seed source was adapted to F42, preserving all assertions.
- Full read-only input identity check: 256 tasks / 1024 games, no effect aggregation.
- Protected historical baseline: 236361 files. Prior SHA baseline is preserved;
  final audit will rehash all protected files.
- UTF-8 execution patching and initial static issues were repaired before G1.
- Full G1/G5 are still NOT_COMPLETED at this checkpoint.

- Expanded combined targeted suite: 122 PASS in 40.22 seconds.
- Static checks: full Ruff/format, 71 src mypy and 31 script mypy, compile PASS.
- Actual TARGETED pipeline: 12 route updates + 4 recovery + 1 U equivalence;
  56 tasks/224 replay games and independent synthetic audit PASS.
- TARGETED native command: normal exit, 676.503 seconds; standalone postcheck PASS,
  no remaining writer/lock. These are pre-G1 engineering evidence, not full G1/G5.
- Final refinements before G1 include true competition last-group handling,
  independent aggregate checks, idempotent native registration and explicit phase leases.

- Final directed regression after atomic publication/tied-rank refinements:
  124 PASS in 38.30 seconds. Full G1/G5 remain pending.

- New-worktree frontend: six tests PASS and production build PASS at 01:33 BJT.
- Locked frontend dependencies installed offline; old node_modules were not reused.
- Final static prechecks: Ruff/format PASS, src mypy 71 files PASS,
  script mypy 31 files PASS, compile PASS.
- Final correctness refinements are included in the upcoming source commit;
  complete G1/G5 must still revalidate the committed version.
