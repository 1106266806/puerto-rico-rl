# F39-F41 diagnostic interpretation, metric correction and terminal audit

This supplements Report92. **Its original greedy-disagreement metric is INVALID. Use the legal-only correction bound below.** All original outputs, logs, failures, manifests, source, seed and budget receipts remain unchanged. No new games or model inference were added.

## Scope and core-code acceptance

Protocol stage_f39_f41_diagnostic_restart_v1 / actual Prompt84: engineering plus fixed F39 diagnosis. Pilot, CAL, formal training, DEV and CONFIRM were NOT_RUN. Learning comparison is NOT_EVALUATED. H remains recommended, F21 remains default, no candidate is selected, promotion is NOT_AUTHORIZED. No deployment, main merge or tag change occurred.

Full G1 and G5 each passed all 12 commands and 997 pytest tests. Each also ran six routes with 12 real updates, 4 recovery updates, 1 old-U numerical-equivalence update, 224 engineering replay games, independent synthetic statistics, native shutdown instruments, six frontend tests and a build. These are engineering counts, never production training.

C/K core training code preserves full H+Adam, frozen H teacher, the same C curriculum and learning rate, and explicit uniform beta 0.10/0.20. C equivalence, nonzero doubled anchor/gradient, frozen teacher and full recovery were exercised. This does not show K is stronger. The later-discovered diagnostic argmax defect also shows G1/G5 PASS alone cannot establish correctness of every reported metric. Frozen scientific source was not changed to hide that defect.

## Complete fixed diagnosis

H and three audited old-C endpoints, X01/X02/M13_EXPERT_TRIPLE/D01, 16 new seeds and four seats: 256 tasks / 1024 games. Actual micro/semantic actions, visible-state sampling and both replay paths completed. There were 47047 sampled states and 141141 H-versus-C comparisons. Diagnosis took 2078.508 seconds, below 5400. Independent raw rank/first-place sums and replays passed with 1e-12 comparison tolerance.

Rank gain is H rank minus old-C rank; positive favors C. First-place gain is C minus H, shown in percentage points (pp). Each model/table has 64 games; the H baseline is shared across three comparisons, not three independent H samples.

| Table | s0C rank / first pp | s1C rank / first pp | s2C rank / first pp |
|---|---:|---:|---:|
| X01 | -0.109375 / -14.0625 | -0.109375 / -9.3750 | +0.015625 / -4.6875 |
| X02 | +0.125000 / +6.2500 | +0.109375 / +4.6875 | +0.015625 / -3.1250 |
| M13_EXPERT_TRIPLE | +0.062500 / +6.2500 | +0.046875 / +6.2500 | +0.046875 / +3.1250 |
| D01 | +0.156250 / +14.0625 | +0.187500 / +17.1875 | +0.093750 / +7.8125 |

X01 (three SLD_v3 opponents) remains the clearest retention concern: first-place rate fell in all three old-C repeats; mean rank worsened in s0/s1 and only slightly improved in s2. X02 mean-rank gains were positive in all three repeats, so this diagnosis does not reproduce a universal X02 rank decline. M13 and D01 had positive rank and first-place gains in every repeat. Four-table results do not replace the previous complete 28-table screen or grant promotion.

On X01, H averaged 16.6875 production, 14.015625 shipped and 14.53125 shipping VP. s0 was 15.203125 / 12.640625 / 13.25; s1 was 15.40625 / 12.171875 / 12.640625. s2 instead reached 18.46875 / 14.953125 / 15.578125. Lower production/shipping co-occurred with worse rank in s0/s1, but the same story does not fit s2. Trade income and leftover money also lacked a consistent direction across all repeats. These associations do not establish that producing less or choosing any particular role was wrong or caused a loss.

## Corrected legal greedy disagreement

For safe KL arithmetic, legal_log_probs clears illegal log terms to zero. The original shadow code then exponentiated them to one and took argmax over the full action domain. Illegal placeholders therefore hid disagreement. The saved legal_ids and H/C probabilities are intact. Actual actions, ranks, first-place results, legal probabilities, KL and visible behavior are unaffected by this argmax defect.

The supplemental ignored helper verified all 256 analysis/shard SHAs, model/seat/action/mask identities, normalized legal probabilities and actual-action probabilities. It computed legal-only greedy choices using NumPy argmax, independently repeated the reduction using Python max on (probability, -action_id), and required identical group and round counts. Ties choose the smallest legal action ID. Original count: 0 differences. Corrected count: 6127 / 141141 comparisons. Independent count error: exactly 0. Eight targeted checks included an explicit nonzero-disagreement example hidden by an illegal placeholder and rejection of corrupt probabilities. Zero additional games or inference; no original output or frozen code was overwritten.

For the same fixed H-origin states, pooling the three C comparisons by state count:

| Table | Role comparison rows | Different legal greedy choices | Descriptive rate | Mean KL(H||C) |
|---|---:|---:|---:|---:|
| X01 | 1536 | 213 | 13.8672% | 0.068440 |
| X02 | 1536 | 235 | 15.2995% | 0.059696 |
| M13_EXPERT_TRIPLE | 1536 | 220 | 14.3229% | 0.073825 |
| D01 | 1536 | 337 | 21.9401% | 0.078378 |

The 1536 role rows per table are 512 H states compared with three C models, not 1536 independent states. X01 role disagreement was 213/1536 versus building-choice disagreement 43/1521 (2.8271%). Role greedy choices changed more often on these fixed samples. D01 Hacienda choices differed 80/201, only 67 H states; sparse ability decisions should not be ranked against common roles without their denominators.

X01 role disagreement included 57/192 comparison rows in round 2 and 33/156 in round 16. Differences are not confined to one terminal choice. First-four/last-four sampling favors the beginning and end of each decision kind; many middle rounds are unsampled. These counts cannot estimate a complete per-phase error rate. Full per-round counts are in the correction JSON, without post-hoc significance claims.

There are no new C/K endpoints. Whether 0.20 reduces drift, improves X9 retention, or sacrifices overall rank remains NOT_EVALUATED. No CONFIRM or formal method claim was made. Lower KL alone is not success. The original final.json and Report92 remain historical receipts; their uncorrected greedy metric must not be reused as valid evidence. A future authorized scientific version should fix the mask regression and run full acceptance before reuse.

## Observer failure and supplemental native proof

Original delivery/postcheck passed, but the original observer refused final safety because denied OpenProcess access remained UNKNOWN. Two old PIDs had been reused by protected svchost.exe services. They were never terminated. A bounded supplemental helper dynamically used native NtQuerySystemInformation creation ticks, cross-checked every snapshot's layout against its own held-handle GetProcessTimes identity, and verified all old identities in two snapshots.

| PID | Expected old creation ticks | Current service ticks at first native recheck |
|---|---:|---:|
| 13072 | 134366103266749066 | 134366115472454054 |
| 42964 | 134366159386800424 | 134366176066033890 |

The original observer_failure/stderr and terminal receipts remain unchanged. Supplemental writer and observer had native self-deadlines <=900 seconds and no later than D-300; their private kill-on-close Job and held writer handle verified actual exit. The supplemental observer then exited and was externally checked by this chat. No driver/controller restart or repeated G1/G5/diagnosis/report/backup occurred. Native snapshot API reference: https://learn.microsoft.com/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation .

All supplemental analysis/publication writers are also registered. This report's writer still requires an external exit check after publication; a writer cannot certify its own exit. The final chat native check is authoritative for safe_to_sleep.

## Real timing and final state

- T0: 2026-10-16T12:18:19+08:00; original scientific closure: 2026-10-16T17:52:27+08:00.
- G1: PASS, 12 commands; elapsed command span 6227.425s; command-duration sum 6227.113s.
- G5: PASS, 12 commands; elapsed command span 6791.463s; command-duration sum 6787.264s.
- Diagnosis: 2078.508s; independent diagnostic audit ended 2026-10-16T17:35:17+08:00. Heavy historical SHA verification preceded original final publication.
- Original delivery postcheck: 2026-10-16T17:53:14+08:00; legal-greedy audit: 30.846s; supplement publication: 2026-10-16T18:12:23+08:00.
- Once-only budget: required=25200s, fits=true, bound SHA unchanged. No rescaling, re-estimation, seed/window reset or new samples.
- formal_training_status=NOT_RUN; formal_samples=0; formal_updates=0; learning_evidence_status=NOT_EVALUATED.
- recommendation_role=H; default_model=F21; candidate_status=NOT_SELECTED_BY_DESIGN; confirmation_status=NOT_PLANNED; promotion_status=NOT_AUTHORIZED.
- Protected historical file set/metadata, original 33 untracked files, main/tags and critical asset SHAs passed verification. Absolute deadline remains 2026-10-17 08:00 BJT; finish early, no extra experiment.

## Git and archive

- Branch: codex/stage-f39-f41-diagnostic-restart.
- Core/Prompt84/Report91 commit: 6cd2dd9d4927640a3a149eabb334f637f5bc5754, pushed and verified.
- Report92 commit: 4f0e125e2903dc56ca4bece51826ab873b88fe68, pushed and verified.
- Both allowed ordinary push attempts are used. This supplement receives a local-only commit; supplementary remote backup is PUSH_PENDING_PUSH_BUDGET_EXHAUSTED. No third push or force push.
- Prompt: prompts/84_STAGE_F39_F41_DIAGNOSTIC_RESTART_PROMPT.md. Reports91/92 retained; this is the next numbered supplement, without overwriting older files.
- Models/raw/replays and supplemental helper/index assets are local ignored files with SHA receipts, not GitHub model backup. main/tags are unchanged; merge requires user decision.

## Local evidence index (SHA256)

```json
{
  "runs\\ppo_baseline\\stage_f39_f41_diagnostic_restart\\diagnostic_result.json": "D2571AB7A31ED482B7012B3A59A9FD83917591DD9B913643543F37C22806B2DE",
  "runs\\ppo_baseline\\stage_f39_f41_diagnostic_restart\\diagnostic_trace_summary.json": "B20B0A23AA4BC3187C3135F8AEB1FE8B4F143B1C79E3258B88FAFE2D07376AA6",
  "runs\\ppo_baseline\\stage_f39_f41_diagnostic_restart\\independent_diagnostic_audit.json": "46AB49F16CB4607589E851D24B6BE56F86E5A06CC3E6112398A0CB14F2679D83",
  "runs\\ppo_baseline\\stage_f39_f41_diagnostic_restart\\delivery_postcheck.json": "4CF8640885A3F1EFF595130226D84D6EC2F8E8E1DB3242AF30B839C4C0B5E9C1",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_postcheck_result.json": "470D9215703BEA8D918F2BAAF63281C10C343D1E9E0369DF246867567759B7C6",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\observer_failure.json": "67D4E2480908795D1D163E22A746F074493047522F840EB8EF17F6C17965A486",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\external_postcheck_result.json": "C53AFF68EC59D36D89A3312E58CD6575290868D78003E1D93B98EC3C65FAEC7F",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\terminal_recovery.py": "E81EDA6633EFE49B8DD43320F7F8748E4C98CA1DAADD10598D69DD8FFA311B8A",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\selftest_result.json": "97F93584649D4D802BDA898CC8FCD2F2CA35DDC8850A6D8E65D11C9E158E4733",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\writer_result.json": "0136CAFD33B766F3BE2C3E5E28A24F8F2836C1373E6F9950F08D5383273DEC34",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\external_exit_check.json": "DCB39BE00608A5D174C994F7B5CBEA155AB8E2BD38BC1F18613FF6D52B0D3187",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\audit_greedy.py": "64D84A7386491F8B3859666E35C166E7409C0232A32AE2030E22485F141A060E",
  "runs\\engineering_validation\\stage_f39_f41_diagnostic_restart\\execution_01\\terminal_recovery_01\\legal_greedy_correction.json": "C24CAFA213F38CACCA1E9DAC00B44B64FA85B813890BFFDC645E7699755FE5F4"
}
```
