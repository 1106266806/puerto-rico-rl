# F31 readonly postprocessing repair

The original F31 execution finished all ten training endpoints and all 14,784
evaluation shards, then failed in intermediate-checkpoint mechanism analysis.
`evaluate_stage_f31.same_state_mechanism` passed `optimizer=None` to the strict
training recovery loader. That loader restores both model and optimizer state,
so `optimizer.load_state_dict` raised `AttributeError`.

The frozen evaluator and original `NEEDS_HANDOFF` evidence remain unchanged.
The separately authorized `scripts/postprocess_stage_f31.py` completes only
existing-data analysis. It supplies an in-memory Adam to the strict loader,
preserving schema/config validation. It never calls `step`, restores training
RNG, writes a checkpoint, samples a new game, or changes training budgets.

The summary and mechanism function bodies retain the original scientific
operations. A regression test compares their syntax against the frozen source,
allowing only the loading adapter, a read-only cached-G5 gate, and output path
changes. The independent audit reconstructs raw tensors and uses multiplicity
weights/einsum rather than the production confidence-interval function.

## Authorized invocation

```powershell
python scripts/postprocess_stage_f31.py --run runs/analysis/stage_f31_postprocess_repair_01
```

The output directory must not exist and must be separate from the old run.
Committed repair files and the original frozen source are checked before work.
An independent watchdog authenticates the supervisor and worker by native
Windows creation ticks and stops the worker on supervisor death or deadline.
The run is capped at 1,800 seconds and the original production cutoff; this
entrypoint does not extend or reopen an experiment window.

Outputs include original byte/mtime inventory, source commit and hashes,
mechanism results, complete summary, independent statistics audit, process
receipt, and watchdog exit record. `POSTPROCESS_COMPLETE` is a new analysis
status; it does not rewrite the old execution status or authorize promotion.

The ten endpoints already contain the full predeclared 524,288 samples each.
Unused wall-clock reserve is not missing training. Extending training merely
to consume that time would change the experiment and requires a new protocol.

The regression suite uses the preserved real `s0R` 131,072-sample checkpoint.
It reproduces the old failure, checks exact loaded weights and RNG/file
preservation, and rejects mismatched config and schema. The complete repair
run itself is the end-to-end smoke check of all fixed mechanism checkpoints.
