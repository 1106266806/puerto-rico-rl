# F21_SHORT_SEARCH_DEV_01 overlap revision 02

The original 12 GiB overlap gate admitted the first paired unit. It completed
in 115.40 seconds, including exact game and fixed-batch replay, backup commit
and native Job exit. The independent witness verified three D/F receipts and
the absence of all five recorded native identities. The next dispatch found
under 12 GiB available RAM and deferred before starting a worker.

The isolated cold replay loaded all three CPU checkpoints, completed the
qualification entry on building root 98, and recorded peak working set
0.531 GiB and peak committed memory 1.635 GiB. The observed active pilot
worker's peak working set was 0.50 GiB. Rounding the larger cold value up to
1.75 GiB and adding the 6 GiB runtime reserve yields 7.75 GiB. The default
startup floor is 9 GiB. This revision uses 10 GiB and retains 2.25 GiB beyond
the rounded estimate for longer trajectories and overlapping work.

Revision 02 preserves the one CPU worker, one Torch thread, 6 GiB runtime
reserve, 600-second pair maximum, exact replay requirements and original
November 26 19:20 Beijing compute cutoff. It keeps the same 72-pair universe,
3-second treatment, seeds, model bytes and all previous scientific source
bytes. No protocol change follows from the first pair's result.

The new launcher writes into `revision02` under the original D and F
artifact identities. It verifies and adopts the first pair by exact payload
SHA and original independent exit witness. It counts that pair once and
dispatches only the remaining 71. Its manifest binds the original manifest,
pilot witness and resource-probe digest. The original manifests, game
records, timestamps and receipts remain available at their original paths.
