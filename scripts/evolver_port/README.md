# Puerto Rico Evolver 1.52 — local Python port

This tool translates Tony Mitton's 2005 Evolver gameplay and computer decisions
into ordinary executable Python. The original statements, priority strings,
decision order, tie handling and workbook DNA are retained. It does not replace
our authoritative game engine and is **not yet admitted to the training pool**.

The original XLS, extracted VBA, generated Python and DNA are local assets under
`runs/`. No permissive upstream redistribution license has been identified; they
are deliberately excluded from Git. This repository distributes the conversion,
VBA compatibility runtime and validation tooling, with attribution.

## Build once

Use the external-opponent Python environment containing `oletools` and `xlrd`:

```powershell
python -m scripts.evolver_port.build <original.xls> <new-build-directory>
```

The builder accepts only the inspected workbook SHA256
`8cf466a3eadc6d1c211e7123ab31fc74865bb5688faa1fde75b2d19b515cf9ab`.
It writes generated Python, all nine worksheet datasets, source line mapping,
and an identity manifest. Unknown syntax fails conversion.

## Run without Excel

Python 3.12+ and its standard library suffice after building. From the repository
or portable bundle directory:

```powershell
python -m scripts.evolver_port.run <build-directory> --seed 0 --games 1
python -m scripts.evolver_port.run <build-directory> --seed 1 --rows 6 6 6 6
```

Four seats and three initial coins are the default. `--rows` fixes the original
worksheet row per seat (6–2005); omitting it retains the original random selection
from each seat's 2,000 strategies. `--players 3` and `--players 5` expose the
original standalone modes, not additional modes in our project's core.
The portable bundle's build-directory is `model`.

The API is `build.load(path, seed)`, `build.prepare(engine, players)`, then
`engine.call("play_one_game", players)`. The original decision procedures are also
available through `engine.call`, with legacy state in `engine.globals`.
This is not an observation/action adapter for our RL schema.

## What was retained

- All 10,000 strategy rows (2,000 each in P1–P5), including duplicates, with
  13 chromosome fields per row: phase triggers and three phases each of role,
  worker placement, building purchase and plantation priorities.
- All seven Computer_Player procedures and active gameplay/decision helpers,
  totaling 44 executable translated procedures.
- VBA lower/upper array bounds, ByRef storage, integer rounding/overflow,
  inclusive For loops, eager boolean operations, string operations and binary32
  Rnd arithmetic. The VB6 Rnd recurrence follows Microsoft's
  [VBMath implementation](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.VisualBasic.Core/src/Microsoft/VisualBasic/VBMath.vb).
- Seed `s` uses the negative-Rnd convention `Rnd(-s-1)` once before play.
  This provides repeatability; it does not recreate a historical timer seed.
- Original legacy rules and any upstream decision quirks are preserved rather
  than silently corrected to match our core.

Five obsolete or UI-only entrypoints explicitly raise `NotImplementedError`:
the two old colonist allocation routines, available-building display, score
display and human input. The read-only form renderer is omitted. Breeding,
mutation, Excel forms and interactive human play are outside this opponent port.
A loop-budget failure raises an error rather than substituting a random move.

## Validate

```powershell
python -m scripts.evolver_port.validate <original.xls> <build-directory> <new-report.json> --games 100
python -m pytest tests/unit/test_evolver_port.py -q
```

Validation compares **every worksheet cell** with the original XLS, audits all
130,000 chromosome fields, reconstructs the generated source exactly, executes
batch games, and compares repeated games' decisions, intermediate states, random
draws and worksheet updates. These are Python reproducibility checks, not Excel
differential proof or a strength benchmark.

`excel_reference.py` is an optional, currently blocked diagnostic. Its temporary
AccessVBOM attempts were restored and the original XLS remained unchanged. The
user accepted the standalone Python deliverable without continuing Excel setup.
Do not interpret the tool's existence as an Excel parity pass.

Before using this opponent against our model, implement and validate the state/
action bridge, hidden-information boundary and rule compatibility. No model
training or formal cross-engine strength claim is part of this delivery.
