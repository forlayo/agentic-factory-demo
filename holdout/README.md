# Holdout scenarios

End-to-end user stories, written by humans, that the agents **never see**.

Why they live outside `product/`: the agents write both the code and the unit tests. If the same
agents could also see the acceptance checks, they could (and sometimes will) make the checks pass
without making the product right. Keeping a set of scenarios out of their reach is the same idea
as a holdout set in machine learning.

When a scenario fails, the factory tells the agents **which user story failed** (`story.md`),
never the expected output.

Each scenario folder has:

| File | Meaning |
| --- | --- |
| `story.md` | One sentence: who does what and what they expect. This is all an agent ever sees. |
| `args` | Arguments for `python -m meetstats` |
| `input.csv` | Input data (optional) |
| `expected_stdout` | Exact expected stdout |
| `expected_exit` | Expected exit code (default 0) |
| `expected_stderr` | Exact expected stderr (optional) |

In a real product these are your end-to-end suites: staging journeys, or hardware-in-the-loop runs
if you ship devices. Judged from outside the code.
