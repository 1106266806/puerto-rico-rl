# Stage F.13A — Gradient Conflict Mitigation Core Preflight

Date: 2026-09-05
Prompt: `prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md`
Branch: `design/stage-f13a-gradient-conflict-core-preflight`
Official Champion: D0
Formal Observation Baseline: V2

## Executive Decision

`F13A_CORE_PREFLIGHT_BLOCKED`

The stage stopped at A1, `Bucket Mapping Audit`, as required by the Prompt.
The formal F4/F10 curriculum contract does not define the requested
`CONTROL_RETENTION_SET`, `MIXED_SET`, and `OTHER_SET` labels, and its bucket
membership is not a disjoint partition of compositions. The F12 frozen rows
also retain ecology labels but not the training-time curriculum-bucket
assignment or sample-weight provenance. Therefore a unique, non-guessing
definition of `g_c`, `g_m`, and `g_o` cannot be established from the protected
inputs.

No projection, gradient decomposition, performance benchmark, or PPO-related
method change was performed after this blocker was found.

## F12 Carry-Forward

The following protected inputs were read without rerunning F11/F12 experiments:

- `reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md`
- `reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`
- `runs/ppo_baseline/stage_f11_compact_ablation/`
- `runs/strategy_diagnostics/stage_f12/`

The required supplementary design input
`prompts/34_STAGE_F13_GRADIENT_CONFLICT_MITIGATION_DESIGN_PROMPT.md` was not
present in the repository. No replacement design was invented.

## Bucket Mapping Audit

F10 reuses the exact F4 bucket contract. The native buckets are:

| F4/F10 bucket | Target | Floor | Composition memberships |
|---|---:|---:|---:|
| `ANCHOR_HISTORICAL` | 0.25 | 0.20 | 7 |
| `STRATEGIC_DUAL` | 0.20 | 0.15 | 6 |
| `MIXED_STRATEGIC_EXPERT` | 0.35 | 0.30 | 6 |
| `EXPERT_CONTROL` | 0.10 | 0.05 | 4 |
| `CONVERSION_CHALLENGE` | 0.10 | 0.05 | 6 |

The F4/F10 contract contains no native fields named
`CONTROL_RETENTION_SET`, `MIXED_SET`, or `OTHER_SET`. It therefore cannot
directly certify the three-set mapping requested by F13A.

The composition membership is also non-disjoint. These compositions occur in
both `MIXED_STRATEGIC_EXPERT` and `CONVERSION_CHALLENGE`:

| Overlapping composition |
|---|
| `S_NEW+QB_v3+HHE_v3` |
| `S_OLD+SLD_v3+HHE_v3` |
| `S_OLD+SLD_v3+QB_v3` |

There are 26 unique compositions but 29 total bucket memberships. Assigning an
overlap to one F13 set, assigning it to both sets, or assigning it by priority
would each be a new rule not present in F4/F10.

## F12 Frozen-Artifact Provenance Audit

F12 persisted the following diagnostic attribution:

| F12 diagnostic bucket | Frozen ecology source |
|---|---|
| `ANCHOR_HISTORICAL` | `M3_D0_3` |
| `STRATEGIC_DUAL` | `M2_SSS` |
| `MIXED_STRATEGIC_EXPERT` | `M7`–`M12` |
| `EXPERT_CONTROL` | `M13_EXPERT_TRIPLE` |
| `CONVERSION_CHALLENGE` | `M8`, `M10`, `M12` |

The `M8`, `M10`, and `M12` rows therefore appear in both the F12 mixed
diagnostic source and the F12 conversion-challenge source. The frozen row
schema contains `ecology`, `seed`, `public_observation_digest`, action/value
fields, and PPO-style credit fields, but no `curriculum_bucket`,
`composition_assignment`, or training sample weight. The state manifest also
does not provide that missing provenance.

Consequently, reusing F12 rows cannot produce disjoint and sample-weighted
`CONTROL_RETENTION_SET`, `MIXED_SET`, and `OTHER_SET` gradients without an
unapproved relabeling or double counting rule.

## Required Stop Condition

```text
F13A_BLOCKED_BUCKET_MAPPING
```

The following worklist items were not executed because the Prompt requires an
immediate stop after an unstable A1 mapping:

- A2 parameter partition;
- A3 projection unit tests;
- A4 C11 frozen milestone gradient probe;
- A5 no-conflict identity;
- A6 performance mini-benchmark;
- A7 formal F13A no-update proof.

This is not a projection failure. It is an input-contract/provenance blocker.

## Scope Safeguard

- PPO training: `NO`.
- `optimizer.step()`: not called.
- Parameter update: `NO`.
- New trained checkpoint: `NO`.
- Rules engine, PPO trainer, reward, network, curriculum, opponent registry,
  and observation schema: unchanged.
- No F13A run checkpoint was created.

The D0 protected checkpoint and prior F11/F12 artifacts remain read-only. The
absence of a complete A7 proof is intentional because the hard A1 stop
preceded that work item.

## Resolution Required Before F13A Can Continue

Provide one authoritative design contract that resolves both points:

1. the exact membership of `CONTROL_RETENTION_SET`, `MIXED_SET`, and
   `OTHER_SET`; and
2. the precedence or provenance rule for compositions shared by F4 buckets,
   plus the corresponding sample weights for frozen diagnostic rows.

After that contract is available, F13A may be restarted on a fresh bounded
execution with the same D0/V2 protection rules. F13B is not authorized by this
blocked result.

## Archive and Git Handoff

- Prompt used: `prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md`
  (already in the archive location; not duplicated or modified).
- Report: `reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md`.
- No historical prompt was deleted, renumbered, or staged.
- This report is the only intended tracked change for the blocked preflight;
  no source-code or training implementation commit is warranted.
