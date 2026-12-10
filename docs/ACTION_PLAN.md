# What only you can do (in order)

0. `export ANTHROPIC_API_KEY=...` then `sweagent doctor --live` (one tiny API call to confirm everything works).
1. Then `sweagent eval --llm anthropic --out eval-results`. Save results.md.
2. Read 2-3 failed traces (`sweagent dashboard`), find the cause, improve the prompt/tools, re-run. Record before/after.
3. Add 10+ REAL bug tasks with `sweagent mine-task` (see README). Prefer small Python projects with fast tests. Hand-written tasks need repo/, hidden/, issue.md, oracle.json; `pytest tests/test_eval.py` proves each is valid.
4. Run with `--samples 3` and compare resolve rate and cost against `--samples 1`.
5. Push to GitHub (public), confirm the CI badge is green, pin the repo.
6. Use the agent on 2-3 `good first issue` tickets in open-source repos; review every diff yourself; follow each project's AI-contribution rules; mention agent assistance in the PR.
7. Fill in docs/RESUME_AND_POST.md with real numbers and publish the post.
8. Rehearse docs/INTERVIEW.md out loud, and be able to explain agent.py and workflow.py from memory.
