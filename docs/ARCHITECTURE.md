# Architecture and design decisions

## 1. Threat model
The model is **untrusted**: it can hallucinate, be prompt-injected by repo content or issue text, and may try (without malice) to make tests pass the easy way. We assume the repository itself may contain hostile instructions.

| Threat | Mitigation |
|---|---|
| Path traversal / symlink escape | Every path resolved and must stay under workspace root (`Workspace.resolve`), tested incl. symlinks |
| Destructive or exfiltrating commands | Denylist (sudo, rm -rf /, pipe-to-shell, env dump, git push/remote/config) |
| Secret leakage to subprocesses | Env scrubbed of `*TOKEN*, *KEY*, *SECRET*, *PASSWORD*` |
| Runaway processes | Wall-clock timeout kills the process group; CPU and memory rlimits |
| Prompt injection pushing code | Agent has **no push capability**; push requires orchestrator verification; PRs are drafts |
| Overwriting history | `.git` writes blocked; agent works on a throwaway copy on its own branch |
| Reward hacking (editing tests) | Policy check fails modified/deleted existing tests |
| Huge or unreviewable diffs | `max_diff_lines` guard |
| Token / cost blow-up | Step cap, token budget, output truncation, context compaction, prompt caching |

Honest limit: a denylist is not a security boundary against a determined attacker. The Docker image is the real boundary.

## 2. Why an orchestrator + agent split
LLM self-reports are unreliable ("tests pass!"). So `finish` is only a *claim*. `workflow.solve` re-runs the suite itself and applies deterministic policy. Only then can a PR be opened. This is the pattern used by production coding agents: probabilistic proposer, deterministic verifier.

### Fail-to-pass verification
"Tests are green" proves little: the suite may have been green before, or the agent may have added a vacuous test. The verifier therefore requires evidence that the change fixes something:
1. baseline suite was failing and is now passing, **or**
2. the agent added a test that **fails on the original code** (we materialise the base commit with `git archive`, drop only the new test files in, and run them) and passes after the fix.
Tests that pass on the original code are rejected as vacuous. Diffs are taken against the recorded base SHA, and `git commit/reset/checkout/stash/...` are blocked, so the agent cannot rewrite history to hide changes.

## 3. Tool design
* Small, orthogonal tools with strict JSON schemas.
* `edit_file` needs a **unique** match and rejects results that fail `ast.parse`. This eliminates most blind-edit corruption.
* Errors are returned as observations (`ERROR: ...`), so the model can self-correct instead of crashing the run.
* Outputs are bounded (head+tail truncation, 400-line reads, 60 search hits).

## 4. Context management
Old tool results are compacted after the 6 most recent. The system prompt and tool schemas are marked for prompt caching since they're identical every turn. Together these keep long runs cheap and inside the window.

## 5. Failure handling
Unknown tool, missing args, tool exceptions, API rate limits (exponential backoff + jitter), model stopping without `finish` (one nudge), identical repeated actions (corrective nudge), step/token limits. Each is covered by a unit test.

## 6. Evaluation methodology
Hidden tests prevent overfitting to visible ones. Oracle runs validate the harness. Metrics: resolve rate, steps, tokens, time. Deterministic doubles (`ScriptedLLM`) make the whole pipeline testable in CI without API calls or flakiness.

## 7. Trade-offs
* Copy-based workspace (simple, safe) vs git worktrees (faster for huge repos).
* stdlib-only GitHub client (zero deps) vs PyGithub (more features).
* Single-agent loop vs planner/executor multi-agent: kept single for debuggability; the Roadmap covers best-of-N patch sampling.
