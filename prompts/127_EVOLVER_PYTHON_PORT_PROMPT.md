# Evolver Python port and Excel reference execution

User authorization (2026-10-30): “允许这个入口并且移植为python，要求保留处理逻辑”.

## Plan and acceptance

1. Temporarily enable the Excel VBA project bridge explicitly authorized by the user,
   record and restore the previous AccessVBOM setting. Use an owned disposable Excel
   process and close without saving the original workbook.
2. Translate Evolver 1.52 gameplay and computer decisions into executable Python,
   retaining statement order, VBA numeric/string/array semantics and original DNA.
   Keep generated third-party-derived source and DNA local under ignored runs/;
   commit only the conversion/runtime/validation tooling and attribution.
3. Compare Python against the Excel reference with identical random draws and DNA,
   checking decisions, intermediate state and final scores. Fail on unsupported code
   or divergences; do not substitute heuristic fallbacks.
4. Provide a standalone headless Python entry, reproducible build manifest and tests.
   Preserve legacy behavior rather than silently correcting upstream game rules.
   This is not admission to our training pool or authorization to start training.
5. Archive results; commit and back up the development branch. Do not modify main,
   existing training runs or release tags.

Scope: gameplay/decision execution. Excel forms and the separate genetic breeding
workflow are not needed to deploy the existing evolved opponents.

## Subsequent scope confirmation

During execution the user saw the original workbook and instructed:
“好的我看到了，确认复制了所有策略就直接用py版本作为这一部分的成果吧”.
Stop pursuing Excel permission changes. Deliver the complete imported strategy
roster and standalone Python gameplay with source/data audits and Python execution
tests. Report the lack of Excel differential verification explicitly.
