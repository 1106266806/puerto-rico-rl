# F53 READY ordering and acceptance
The F52 failure was an unarranged test schedule: the shared asynchronous supervisor could
complete all eight tiny jobs before all four children announced READY. It did not dispatch
to a non-ready child or duplicate a commit. F53 arranges the test's required four-READY state
using per-worker Events and an observed-READY completion barrier, preserving all assertions.
The real four-seat F21 evaluation test uses a test-invocation completion gate for the same
four-READY requirement. No production scheduler barrier or SHA relaxation is introduced.
Full-body pytest preflight complements authenticated callback spawn/import probes.
F53 remains engineering-only; CAL640/DEV6400 and all science effects stay sealed.
