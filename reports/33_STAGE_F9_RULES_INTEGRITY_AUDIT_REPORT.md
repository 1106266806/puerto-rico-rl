# Stage F9 — Rules Integrity Audit Report

Date: 2026-09-04
Prompt: prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md
Branch: audit/stage-f9-rules-integrity
Audit base: 2dab4ad (analysis/stage-f8-3-compact-relational-frozen-probe)

## Executive Decision

~~~
RULES_INTEGRITY_PASS
NO_RULE_DEFECT_FOUND
~~~

The official Basic Game rules were checked against the current headless engine
for the Hospice, University, Captain shipping, and Craftsman production
clusters. All required micro-scenarios passed. No production rule code, RL
code, observation, reward, network, curriculum, checkpoint, or training
artifact was changed or generated.

The carried-forward strategy status remains:

- Official Champion: D0 @ global 1.3M
- Formal PPO observation baseline: V2 @ global 1.4M
- Future PPO rule gate: CLEARED for design work only; this audit did not run
  PPO or authorize a training run.

## Official Rule Sources

The final authority was the Rio Grande Games original Basic Game rules PDF,
restricted to the four-player Basic Game and excluding expansions and house
rules:

[Rio Grande Games — Puerto Rico Official Basic Game Rules PDF](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)

Relevant locations in that PDF:

- Craftsman: PDF p. 5 / printed p. 6.
- Captain and loading rules: PDF p. 6 / printed p. 7.
- Hospice: PDF p. 9 / printed p. 10.
- University: PDF p. 10 / printed p. 11.

## Official Rule Evidence Ledger

| Rule | Official PDF page | Short exact quote | Interpretation | Current behavior | Result |
|---|---:|---|---|---|---|
| Hospice occupancy and normal tile | 9 | “occupied hospice” | The building must already be staffed; the effect is available for a plantation or quarry placed by its owner. | _apply_settler() checks occupied status after the normal tile is placed and opens an optional Hospice decision. | PASS |
| Hacienda/Hospice exception | 9 | “does not get a colonist for the extra tile” | The Hacienda face-down extra tile is excluded; the later normal Settler tile remains eligible. | _apply_hacienda() does not create a Hospice target; _apply_settler() does. | PASS |
| University occupancy and size | 10 | “only one colonist” | An occupied University may staff the newly built building, including a multi-circle production building, by exactly one colonist. | _apply_builder() opens one optional decision and _apply_university() increments one target by one. | PASS |
| Captain mandatory loading | 6 | “must load if he can” | A player cannot pass while a physical or eligible Wharf shipment exists. | _advance_captain() searches for an action and legal_actions() exposes no Pass in that state. | PASS |
| Captain maximum actual load | 6 | “most goods” | For one good type, all ships tied for maximum actual load remain legal; largest capacity alone is not the criterion. | _physical_ship_options() compares min(player_goods, remaining_capacity) and retains every maximum tie. | PASS |
| Craftsman privilege timing | 5 | “last duty” | The chooser’s extra good is resolved after all normal production. | _prepare_craftsman_bonus() runs only after the full clockwise production cursor completes. | PASS |

## Hospice Audit

The implementation matches the official occupancy, optionality, legality, and
fallback rules:

- A Hospice with zero colonists has no effect.
- A staffed Hospice applies to a normal plantation or a legal quarry.
- The effect is optional: UseHospice() and PassOptionalAction() are both
  legal when the effect can be used.
- The colonist is taken from the general supply first, then the colonist ship.
- If both sources are empty, no Hospice decision is opened and the new tile
  remains unoccupied.

Focused H1–H6 scenarios all passed:

| Case | Expected | Result |
|---|---|---|
| H1 staffed Hospice + normal plantation | optional colonist placement | PASS |
| H2 unstaffed Hospice + normal plantation | no Hospice effect | PASS |
| H3 staffed Hospice + quarry | optional colonist placement | PASS |
| H4 staffed Hospice + Hacienda extra tile | no colonist on extra tile; normal tile may use Hospice | PASS |
| H5 empty supply + one colonist on ship | ship fallback places one colonist | PASS |
| H6 both sources empty | no colonist and no invalid decision | PASS |

## University Audit

The implementation checks occupancy before allowing the effect to staff the
newly built building. A newly built building starts at zero colonists, so a
University built during the same Builder action cannot staff itself. The
effect is optional and places exactly one colonist, including on a production
building with three circles. Supply fallback is general supply, then ship,
then no effect when both are empty.

Focused U1–U5 scenarios all passed:

| Case | Expected | Result |
|---|---|---|
| U1 staffed University + build | optional one-colonist decision | PASS |
| U2 unstaffed University + build | no University effect | PASS |
| U3 staffed University + multi-circle production building | exactly one colonist | PASS |
| U4 build University with no previously staffed University | no self-activation | PASS |
| U5 empty supply + one colonist on ship | ship fallback places exactly one | PASS |

## Hacienda/Hospice Interaction

The official exception is preserved as a distinct state-machine path:

1. _apply_hacienda() draws and places the hidden extra plantation.
2. That path continues to _prepare_settler_choice(..., hacienda_used=True);
   it does not create hospice_target.
3. The normal face-up plantation is later handled by _apply_settler() and can
   open Hospice.

The H4 test verifies both sides of the boundary: the face-down extra tile has
zero colonists, while the later normal tile can receive one.

## Captain Shipping Rule

The official loading rules require a player to load when possible, load only
one good type per turn, load all available units of that type up to the chosen
ship’s remaining capacity, and choose the empty ship that permits the maximum
actual load. Every ship tied at that maximum remains a legal choice.

The current implementation has the required layers:

- _physical_ship_options() handles existing-good ships, empty ships, and
  maximum actual load ties.
- _captain_actions() adds a staffed Wharf only as an alternative legal
  action; it does not add Pass.
- _apply_ship() updates ship good, load, player goods, and VP.
- _clear_full_ships() clears full ships only; partial and empty ships remain.

## Captain 5/6/7 + 6 Corn Case

With empty physical ships of capacity 5, 6, and 7 and six corn:

~~~
ship 5 actual load = 5
ship 6 actual load = 6
ship 7 actual load = 6
expected legal capacities = {6, 7}
actual legal ship ids = {1, 2}
~~~

The canonical exact legal-action test passed. This is the key distinction
between maximum actual load and always choosing the largest ship.

## Captain Legal-Action Matrix

| Case | Expected legal ship capacities | Actual legal ship ids | Result |
|---|---|---:|---|
| Canonical: 6 corn + empty 5/6/7 | {6, 7} | {1, 2} | PASS |
| C1: 6 goods + empty 5/7 | {7} | {2} | PASS |
| C2: 4 goods + empty 5/7 | {5, 7} | {0, 2} | PASS |
| C3: 8 goods + empty 5/7 | {7} | {2} | PASS |
| C4: 6 goods + empty 6/7 | {6, 7} | {1, 2} | PASS |
| C5: good already on a partial ship | existing-good ship only | {0} | PASS |
| C6: one good type across physical ships | no split across ships | one occupied ship | PASS |
| C7: shipment capacity update | exact load and remaining capacity update | verified after action | PASS |
| C8: legal shipment exists | Pass is illegal | no Pass | PASS |
| C9: full/partial cleanup | full clears, partial remains | verified | PASS |

## Craftsman Production Timing

The official sequence is:

1. The role chooser produces first.
2. Other players produce in clockwise order.
3. Only after normal production is complete does the chooser resolve the
   additional-good privilege.

_prepare_craftsman_actor() and _advance_craftsman_actor() enforce the complete
production cursor before _prepare_craftsman_bonus() is called. The P1 and P3/P5
scenarios explicitly leave the chooser’s bonus decision pending until later
players have changed the public supply.

## Craftsman Privilege Supply Semantics

The bonus is not reserved before normal production. It is computed at privilege
resolution from the chooser’s actually produced good types and the current
goods supply. Therefore:

- a later player can exhaust a candidate bonus type;
- the bonus legal set contains only eligible types still in supply;
- the chooser’s own last barrel can remove the bonus option;
- the bonus is optional and consumes one supply barrel only when used.

Focused P1–P6 scenarios all passed:

| Case | Expected | Result |
|---|---|---|
| P1 later normal production exhausts corn | no corn bonus | PASS |
| P2 indigo remains after normal production | indigo bonus legal | PASS |
| P3 multiple types, only one remains | only remaining eligible type legal | PASS |
| P4 chooser consumes last barrel | no bonus of that type | PASS |
| P5 later player changes supply | final bonus set uses post-production supply | PASS |
| P6 optional bonus pass | Pass legal; no supply consumed | PASS |

## Rule-to-Code Mapping

| Rule cluster | File and line range | Functions / behavior |
|---|---|---|
| Hospice normal placement | src/puerto_rico/core/engine.py:321-361, 966-1037 | Settler actor/choice preparation and normal plantation/quarry placement |
| Hacienda interaction | src/puerto_rico/core/engine.py:1038-1070 | Face-down extra tile and hacienda_used context; no Hospice target |
| Hospice resolution | src/puerto_rico/core/engine.py:1071-1106 | Optional pass, supply-first/ship-fallback colonist placement |
| University availability | src/puerto_rico/core/engine.py:427-439, 1158-1197 | Occupied University check after build; optional decision creation |
| University resolution | src/puerto_rico/core/engine.py:1198-1221 | Exactly one colonist with supply fallback |
| Captain legal selection | src/puerto_rico/core/engine.py:584-625 | Actual-load maximum, ties, mandatory captain progression, Wharf alternative |
| Captain cleanup | src/puerto_rico/core/engine.py:697-715 | Full-ship clearing only |
| Craftsman production | src/puerto_rico/core/engine.py:488-560, 1222-1244 | Supply-limited production and clockwise cursor |
| Craftsman privilege | src/puerto_rico/core/engine.py:511-531, 1245-1271, 1414-1433 | Post-production eligible set, optional bonus, supply consumption |

## Existing-Test Audit

The audit reviewed the existing rule evidence in:

- tests/rules/test_optionality.py: optional Hospice, University, Craftsman,
  and mandatory Captain semantics;
- tests/rules/test_violet_matrix.py: occupied building interactions and
  Harbor/Wharf coverage;
- tests/rules/test_p0_remediation.py: earlier Captain maximum-load repair;
- tests/golden/test_captain.py: Captain tie, same-good, Wharf, and storage
  behavior;
- tests/integration/test_server_api.py: Captain tied-ship API exposure;
- reports/07_OPTIONALITY_AUDIT_REPORT.md: earlier automatic-Hospice and
  automatic-Craftsman-production defects that were already repaired;
- reports/08_VALIDATION_REPORT.md: historical pre-remediation Captain
  maximum-load finding;
- reports/32_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md: the three
  F9 rule clusters intentionally left as a pending future gate.

The earlier Captain finding was fixed by the pre-F8.3 rule commits and is not a
new F9 mismatch. F9 added the complete scarcity/timing matrix that was missing
from the formal audit; existing tests were not treated as sufficient proof by
themselves.

## New Regression Tests

Added tests/rules/test_f9_rules_integrity.py with 27 focused tests:

| Cluster | Tests |
|---|---:|
| Hospice H1–H6 | 6 |
| University U1–U5 | 5 |
| Captain canonical + C1–C9 | 10 |
| Craftsman P1–P6 | 6 |
| Total | 27 |

No file under src/ was changed.

## Bug Findings

~~~
Count: 0
Status: NO_RULE_DEFECT_FOUND
~~~

All official expectations in scope matched the current implementation and
passed the new exact legal-action and supply-timing tests.

## Bug Severity

Not applicable. No R0–R4 bug was found, so there is no active trigger,
transition corruption, or rule-fix migration to classify.

## Historical Trigger Frequency

Because the current audit found no active defect, no old/corrected
counterfactual trigger count is applicable and no 50-state counterfactual was
run. The scan inventory was recorded to avoid confusing “no defect found” with
“no history inspected”:

- Historical reports present before this report: 32.
- Files under runs/: 1,659.
- F5 persisted real-replay game records: 352.
- F6 frozen record-index entries: 6,763.
- Run text/JSON files containing one of the audited rule terms: 268.
- F8.3 carried persisted rollout rows: V2 1,984 and V3 1,975.

Active F9 mismatch triggers: 0; affected games: 0; affected decisions: 0.

## Historical Training Impact

~~~
TRAINING_IMPACT_NONE
~~~

No F9 rule mismatch was found, so no historical games, decisions, ecologies,
checkpoint claims, or policy preferences require reclassification. The earlier
pre-remediation Captain finding remains historical context only; this branch
contains the repaired implementation and no new transition change. Existing
PPO infrastructure, replay tooling, evaluation tooling, and the D0/V2 status
are unaffected by this audit.

No PPO training, PPO smoke, optimizer update, checkpoint generation, or policy
promotion was performed.

## Replay Compatibility

~~~
PASS
~~~

There was no production rule change, rule-version change, action-schema change,
or observation-schema change. Existing replays remain compatible. Same-process
and cross-process deterministic replay, a real generated replay envelope, and
the replay state hash were revalidated.

## Fixes Applied

Production rule code changed: NO
Rule version changed: NO
RL/observation/reward/network/curriculum changed: NO

The only implementation addition is rule regression coverage in
tests/rules/test_f9_rules_integrity.py; this report is the corresponding
documentation artifact.

## Validation

| Check | Result |
|---|---|
| python -m pytest tests/rules/test_f9_rules_integrity.py -q | PASS — 27 passed |
| targeted existing rule suite | PASS — 54 passed |
| python -m pytest -q | PASS — 253 passed |
| ruff check src tests scripts validation | PASS |
| mypy src/puerto_rico/core tests/rules/test_f9_rules_integrity.py | PASS — no issues in 13 source files |
| python -m compileall -q src scripts tests validation | PASS |
| python scripts/play_random_games.py --games 1000 --seed 0 | PASS — 1,000 games, 269,603 decisions, deterministic replay checked |
| python scripts/validate_cross_process_replay.py --games 20 --seed 0 | PASS — 40 configurations, 10,618 decisions |
| Generated replay envelope + scripts/validate_replays.py | PASS — fields and state hash |
| python validation/acceptance_audit.py | PASS — 18 PASS, 0 FINDING, 0 FAIL |
| Rule micro-scenarios | PASS — H 6/6, U 5/5, Captain 10/10, Craftsman 6/6 |

## PPO Rule Gate

~~~
PPO training: NO
Optimizer update: NO
New checkpoint: NO
Promotion: NO

RULES_INTEGRITY_PASS
PPO_RULE_GATE = CLEARED
~~~

CLEARED means a future controlled experiment may be designed. It does not
mean this prompt executed PPO.

## Next Experiment

~~~
COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN
~~~

This is the next design route from F8.3 after the rules gate. It is not
executed by Stage F9.

## Git Handoff

- Branch: audit/stage-f9-rules-integrity.
- Test commit: c022bb0 test: add F9 rules integrity regression coverage.
- Report commit: created separately with
  docs: record Stage F9 rules integrity audit.
- Push target: origin/audit/stage-f9-rules-integrity.
- Push policy: one ordinary push attempt after the report commit; no force push,
  merge, tag, reset, rebase, or deletion of historical Prompt files.
- The untracked historical Prompt files under prompts/07–prompts/30 were
  preserved and were not staged.

Prompt archive used:
prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md

Report archive:
reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
