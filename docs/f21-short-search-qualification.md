# F21_SHORT_SEARCH_QUAL_01

This engineering qualification answers whether the existing frozen policies and
public-state simulator can complete fair short searches within interactive
latency targets. It implements P5 of the next-generation expert-pool plan.
The earlier `F21_FINITE_SEARCH_01` result and files remain sealed.

## Search

- Only role choice and building or pass are eligible. The root policy, legal
  action masks, role candidates, top four buildings, pass, and independently
  sampled extra building use the existing frozen-policy interface and candidate
  generator.
- Every candidate in a batch receives the same fresh synthetic deck and
  independently sampled opponent per seat. The opponent distribution is the
  existing Strategic, SLD v3, QB v3, and HHE v3 pool. Each simulated player uses
  its own ordinary observation. Neither the actual future deck nor actual
  opponent labels enter the search.
- Apply the candidate action and at most one more focal policy action, counting
  a focal codec micro-action as one action to match PPO. Simulate intervening
  opponent turns through the engine. At the next focal turn, evaluate the
  checkpoint's own critic. A nonterminal leaf contributes `0.99² × V(leaf)`.
  Terminal leaves use the checkpoint's terminal-rank reward discounted by
  `0.99^(focal actions − 1)`. This critic can be inaccurate under the simulated
  opponent distribution. The engineering measurements do not validate its
  decisions.
- Maximize the sum of estimated returns over complete candidate comparisons.
  Ties prefer the original action, then higher frozen logit, then lower action
  id. Partial batches contribute no scores. Unexpected rule, history, or
  numeric errors fail the unit.

## Fixed context qualification

- Use the original 24 balanced performance indices from the immutable 108 DEV
  context artifact. Pin the public context, three checkpoints, and original
  PPO configuration by SHA256. Restore and load inputs from the verified F
  backup in an isolated directory.
- Compare 0 seconds (plain frozen policy), 1 second (at most eight complete
  batches), and 3 seconds (at most 32 complete batches). Use the same root
  seed and candidate set on both search tiers, derived from this protocol and
  the old context index. Return the baseline if fewer than two complete
  batches are scored. Report partial batches and returns explicitly.
- Before the timed runs, repeat two fixed batches per root and verify exact
  equality of candidates, sums, action, and complete-rollout counts. Timed
  replay verifies the same fields using the saved number of completed batches.
- Latency starts before public-root reconstruction and model encoding, with
  model loading and replay verification measured outside the timed section.
  One worker uses one Torch CPU thread. Stop search work 50 ms before the
  target and report nearest-rank p95 and maximum observed latency.
- A tier qualifies if at least 23 of 24 roots finish two complete comparisons,
  p95 is at or below the target and every root satisfies public reconstruction,
  fixed-batch replay, legal action, frozen-weight and baseline parity checks.
  Report coverage by role/building and early/middle/late strata, candidate
  count, actual runtime, completed and partial batches, and fallback.

If neither tier qualifies, retain the unwrapped policy. A qualifying tier is
eligible for a separately frozen, full-game DEV paired comparison under fresh
seeds, matched weights, opponents, and four seats. Use the fastest
qualifying tier. Only that comparison can estimate an effect on game rank and
score margin. No model training, labels for training, or policy promotion is
within this engineering qualification.
