# External search compatibility diagnostic — first pass

2026-10-30. User explicitly cancels the outstanding 98 games of screening 01.
Its two completed results and historical closed manifest remain unchanged; the
historical remaining list is not authorization to resume it.

Code: `780926c`. Prompt: `prompts/129_EXTERNAL_SEARCH_COMPATIBILITY_AUDIT_PROMPT.md`.
This is an initial diagnostic, **not native-strength certification or a completed
action-equivalence audit**. No training, promotion, or new full-game strength claim.

## Findings

Competition's original `env._execute_auto_actions` automatically advances single
legal actions, including forced Mayor placements. Our shared ForwardModel instead
spent rollout steps on these. A separate CompressedModel now advances precisely
the same forced transitions without spending a new search ply. A complete-game
test checks exact state hashes and micro states against explicit advancement.
Old screening code is untouched; the correction is an isolated candidate.

The native Competition Mayor also uses micro actions (one colonist to a chosen
location). Therefore the earlier observation that a Mayor phase exceeds 40 micro
steps does **not by itself** establish degradation relative to the native program.
Our fixed target/count sequence also differs from free placement order. That
action-domain equivalence issue remains unresolved by singleton compression.

TAG's depth changed from the standalone smoke's 100 to 40. Its count-action
heuristic mappings are not native action equivalence. Compression is tested as
a candidate for TAG; native-equivalence of its skip behavior is not certified.
Both algorithms still require evaluation of effective horizon and random rollout
quality. Competition's truncated value is +1 for leaders, -1 for others, zero
when all tied; more simulations do not repair that coarse economic evaluation.

## Independent paired-position test

Read the preserved game000 replay and select 24 non-singleton positions, at most
one per decision kind / five-round bucket. Reconstruct each exact original state.
All variants use the same sampled hidden world and fixed algorithm seed for each
position. Suggestions are recorded but **never replace the replay's actions**.
Final replay hash matches. These positions are diagnostic development data, not
independent held-out strength samples. No result selects a champion.

| Variant | Iterations | Rollout depth | Total decision seconds, 24 positions |
|---|---:|---:|---:|
| Competition baseline | 60 | 40 | 9.191 |
| Competition compressed | 60 | 40 | 23.876 |
| Competition compressed | 240 | 40 | 96.006 |
| TAG baseline | 60 | 40 | 13.617 |
| TAG compressed | 60 | 40 | 26.825 |
| TAG compressed, deeper | 60 | 100 | 63.314 |

Competition compression changes 12/24 chosen actions; increasing its iterations
after compression changes 11/24. TAG compression changes 13/24; deeper rollout
after compression changes 14/24. These are **choice differences, not improvement
rates**. Compression executes more actual transitions at the same ply budget;
its greater cost means an equal-wall-time comparison is still required.

Validation: transition-equivalence test PASS; Ruff PASS; mypy PASS. Diagnostic
execution code was committed before comparison. Existing input bundle and two
copies remain available; this diagnostic never alters them. Existing Windows Job
supervisor bounded the child to 600 seconds and absolute compute cutoff 14:00.
Child exited 0 and Job closed successfully. No old 98-game dispatch occurred.

Primary evidence: `D:/PuertoRicoArtifacts/EXTERNAL_SEARCH_AUDIT_01/positions01.json`
and `native/command_fcd1a4f69104490b97df222b5de76e1d/`.
Backup: `C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_SEARCH_AUDIT_01/`.

## Outstanding work before claiming preserved strength

1. Native-versus-adapted Mayor and storage action equivalence, including partial
   placements, all-forced turns and heuristic ranking of corresponding actions.
2. Instrument real rollout semantic progress; compare equal computation time as
   well as equal iteration counts. More costly search cannot be credited as a
   representation-only gain.
3. Only after conformance, run small paired full games on new seeds and rotated
   seats. Do not claim these 144 single-position searches measure win rate.

The first audit and small diagnostic are complete; native-strength preservation
and full-game superiority remain unverified. Keep candidates out of the expert
training pool pending those checks. Development branch only; no main merge or Tag.
