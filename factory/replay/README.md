# Replay: a scripted run

Not an agent. These are files written by an AI agent for this demo, replayed by `--agent replay`
so the demo runs offline, for free, and the same way every time. They include two realistic
mistakes, placed on purpose, that the harness catches:

- `T3/attempt1` breaks the tie rule of AC-5. Its own test catches it; `attempt2` fixes it.
- `T4/attempt1` sorts rooms by name. Its own tests pass (they only use the spec example), but
  the holdout scenario `02-ranking-rooms` and the evaluator catch it. `FIX1` fixes it.
