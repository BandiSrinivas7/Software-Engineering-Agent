# Interview and resume kit

## Resume bullets (edit numbers after you run the eval with your key)
**Software Engineering Agent** | Python, Claude API (tool use), GitHub REST/Git, pytest, Docker, GitHub Actions
* Built an autonomous coding agent that investigates repositories, reproduces failures, patches bugs and opens verified draft PRs from GitHub issues, using a tool-calling loop with 10 sandboxed tools.
* Designed a **trusted-orchestrator / untrusted-agent** architecture: independent re-verification, fail-to-pass evidence, a test-tampering guard and diff-size limits gate every push, so the agent cannot ship unverified or reward-hacked changes.
* Hardened execution with path confinement, command policy, secret-scrubbed environments, process-group timeouts and rlimits; shipped a Docker image for untrusted repos.
* Built an evaluation harness with held-out hidden tests, tracking resolve rate, steps and tokens; added deterministic model doubles so all 93 tests and CI run offline in about 30s.
* Reduced cost and failure modes via prompt caching, context compaction, token/step budgets, loop detection and API retry with backoff.

## 60-second pitch
"I built an agent that resolves GitHub issues end to end. The interesting part isn't the LLM call, it's the system around it. The model only proposes changes inside a sandbox. A separate orchestrator re-runs the tests, checks it didn't edit existing tests to cheat, and only then pushes a draft PR. I measured it with hidden tests so I'm not fooling myself, and I made the whole pipeline testable offline with scripted models."

## Likely questions
**How does the agent loop work?** Send messages + tool schemas, execute returned `tool_use` blocks, append `tool_result` blocks, repeat until `finish` or a budget trips. See `agent.py`.

**How do you stop it doing something dangerous?** Layers: path confinement, command denylist, env scrubbing, timeouts/rlimits, no push tool, `.git` protected, draft PRs, Docker. Be candid that a denylist alone isn't a boundary; the container is.

**A green test suite proves the fix, right?** No. It may have been green before, or the agent may add a test that passes either way. My verifier demands fail-to-pass evidence: the baseline was failing, or the agent's new test fails on the original code (I check that in a clean checkout of the base commit). Covered by `tests/test_fail_to_pass.py`.

**What if the agent edits the tests until they pass?** The policy check flags any modified/deleted pre-existing test file and fails verification. Covered by `test_test_tampering_is_caught`.

**How do you know it works?** Hidden-test eval, and oracle runs to validate the harness itself. I can state exactly what the 4/4 oracle number does and doesn't mean (harness validity, not agent skill).

**How would you handle large repos?** Repo map / symbol index (tree-sitter), embeddings or BM25 retrieval, worktrees instead of copies, context compaction already in place.

**How would you reduce cost?** Prompt caching (done), compaction (done), cheaper model for exploration with a stronger one for the edit step, early exit when tests pass.

**Prompt injection?** Issue text and repo files are untrusted. The design assumes the model *can* be manipulated, so the blast radius is limited: no network tool, no push capability, verified drafts only.

**What would you do with more time?** SWE-bench Lite adapter, best-of-N candidate patches ranked by tests, GitHub App webhook mode, richer metrics dashboard.

## Demo script (3 minutes)
1. `sweagent demo`: show the live step trace.
2. Open `sweagent-runs/*/report.md` and `trace.jsonl`.
3. Show `test_test_tampering_is_caught` to explain the verifier.
4. With your key: `sweagent solve --github you/repo#1 --open-pr` on a repo you own with a seeded bug.
