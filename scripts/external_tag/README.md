# TAG four-player deployment probe

Runtime: upstream `TAG-pytag.jar` v4.0 (commit
`ab51aaa987776c1a85d919deb06324a6d28c840c`), SHA256
`5e3ddd8023d4ba76de03cec7fd684f520d11cb09c78ab972fe5e2180f6b9c48f`.
The separately downloaded master source archive is commit
`033232baa88bac4b6a1fe14fae62939193cdf9f7`; it is **not** the source identity of
the release binary. No claim is made that the binary was rebuilt locally.

`TagSmoke.ThreeCoinParameters` changes the four-player starting doubloons from
2 to 3 and preserves that setting in parameter copies. The game, GUI and other
parameters are otherwise upstream. This is a deployment adaptation, not a full
rules-equivalence certification.

`mcts_smoke.json` adapts upstream
`data/puertorico/agents/MCTS_HeuristicPW.json` for the release API:

- `rolloutTermination: DEFAULT` is obsolete; use the current default `EXACT`.
- `advantageFunction` is obsolete; use `actionHeuristic`.
- Remove unsupported `expansionPolicy` and unused `epsilon`.
- Retain the 40 ms search budget, progressive widening, Puerto Rico action
  heuristic and Leader state heuristic. This is a candidate configuration,
  not a reproduced historical agent/strength result.

Source: https://github.com/GAIGResearch/TabletopGames (MIT).
The upstream license remains with the downloaded source archive. Configuration
adaptation attribution: GAIG Research / TAG contributors.

Run `scripts/external_opponents_deployment.py ROOT` using the isolated Python
environment described in report 162. It verifies input hashes, compiles this
wrapper, and runs bounded standalone engineering games. Search observation
redaction and integration with our authoritative engine are separate work.
