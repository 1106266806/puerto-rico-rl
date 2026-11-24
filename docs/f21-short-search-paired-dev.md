# F21_SHORT_SEARCH_DEV_01

This development evaluation measures the effect of the qualified three-second
search wrapper on full games with the F21 M policies. The search algorithm, CPU
models, and public information boundary are frozen as in
[F21_SHORT_SEARCH_QUAL_01](f21-short-search-qualification.md).

The 24-root qualification measured 15/24 effective at 1 second and 24/24 at
3 seconds, with p95 of 0.957 and 2.957 seconds respectively. The zero-search
control matched the frozen policy on all 24 positions. Only the 3-second
profile passed. The original qualification can be found under
`D:/PuertoRicoArtifacts/F21_SHORT_SEARCH_QUAL_01`, with its separate F backup
and independent process-exit witness.

## Paired design

- Two exact new DEV seeds, `43000000000000` and `43000000000001`. Three frozen
  M checkpoints, three tables (S/E/M2 from the original finite-search work),
  each of four focal seats, both arms. The 72 pairs yield 144 complete games
  if every pair completes. S and E preserve clockwise opponent order. M2
  uses permutations 0 and 3 of the registered order, by seed index.
- Both arms run the same initial game seed, model, seat, and fixed true
  opponent configuration. The control runs the unwrapped model. The
  treatment uses the qualified 3-second search on role and building roots.
  Fallback is part of the treatment. Search receives only the public context,
  ordinary policy observation, and synthetic stream independent of the
  environment RNG. No sample replacement or extension is permitted.
- Recompute each saved search with its saved complete-batch count during exact
  replay. Rebuild the public context, compare its digest, replay every
  action, and verify final state, scores and rank against the recorded game.
  Check the frozen model before and after. Each verified arm is committed
  independently. A pair counts only after both arms verify and an atomic
  paired receipt is published.
- Report baseline minus enhanced competition rank, enhanced minus baseline
  VP margin against the strongest opponent, and joint-first rate changes.
  Summarize the completed pairs by model, true table, and seed. Report
  realized search latency, coverage and fallback. A partial sample is
  progress only. This two-seed DEV comparison is descriptive and does not
  trigger promotion, training, or a formal strength claim.

## Execution window

Use one native-bounded CPU worker and one Torch thread. Verify both source
input copies and cold-restore from the F backup. Primary results go to
`D:/PuertoRicoArtifacts/F21_SHORT_SEARCH_DEV_01` and verified backup artifacts
to the same identity under `F:/PuertoRicoArtifactBackup`.

The first pair is also the real-entry pilot. It uses the same code, game
protocol and receipts. The controller dispatches another pair only when the
next bounded unit and recovery can fit before 2026-11-26 19:20 Beijing time.
Each pair has a 600-second native maximum, with a 30-second return/reclaim
margin within the unit. During overlap with E6 and P3, the host starts a new
pair only with at least 12 GiB available RAM and checks the 6 GiB runtime
reserve through game and replay. No game seed, opponent
identity, run window or gate changes based on the pilot result.
