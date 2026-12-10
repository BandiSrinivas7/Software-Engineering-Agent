# sweagent: Autonomous Software Engineering Agent

An agent that takes a GitHub issue, **investigates the codebase, reproduces the bug, writes a fix, runs the tests, and opens a draft pull request**, with an independent verification layer so it can't ship a "fix" that merely games the tests.

```
$ sweagent solve --github acme/api#128 --open-pr
cloning acme/api ... baseline: 1 failing test
  → search_code  "def apply_discount"
  → read_file    shop/pricing.py
  → edit_file    shop/pricing.py
  → run_tests    ✓ 3 passed
VERIFIED | steps=7 tokens=21,430 | draft PR: https://github.com/acme/api/pull/131
```

![demo](docs/assets/demo.gif)

## Why this project is different from a "ChatGPT wrapper"

| Concern | What this project does |
|---|---|
| **Autonomy** | Real tool-use loop (Claude tool calling): orient → reproduce → diagnose → fix → verify |
| **Safety** | Path confinement, command denylist, scrubbed env, timeouts + rlimits, `.git` protected, Docker image |
| **Trust** | Agent cannot push. An orchestrator **re-runs tests independently** and enforces policy before any PR |
| **Anti-reward-hacking** | Modifying/deleting existing tests fails verification (agent may add new tests); `git commit/reset/...` blocked and diffs taken against a recorded base SHA |
| **Fail-to-pass proof** | A green suite is not enough: either the baseline was failing and now passes, or the agent's NEW test fails on the original code and passes on the fix (checked in a clean baseline checkout) |
| **Reliability** | Step + token budgets, loop detection, context compaction, recoverable tool errors, API retries/backoff |
| **Measurement** | Eval harness with **held-out hidden tests** and resolve-rate / steps / token metrics |
| **Observability** | JSONL trace of every model and tool call, Markdown report, patch artifact, static HTML dashboard |
| **Reliability at scale** | `repo_map` symbol index for fast orientation; `--samples N` best-of-N patches ranked by tests then diff size |
| **Engineering** | 93 tests, CI matrix, Docker, typed code, zero runtime deps beyond the model SDK |

## Architecture

```mermaid
flowchart LR
    I[GitHub issue / local issue] --> O
    subgraph O[Orchestrator: workflow.py, trusted]
      W[Isolated git workspace copy] --> B[Baseline tests]
      B --> A
      A --> V[Independent verification]
      V --> P[Policy checks]
    end
    subgraph A[Agent loop: agent.py, untrusted]
      L[LLM: Claude] <--> T[Tools]
    end
    T --> S[Sandbox: sandbox.py]
    S --> W
    P -- verified only --> G[GitHub: push branch + DRAFT PR]
    P --> R[report.md, patch.diff, trace.jsonl]
```

**Key idea: separate the untrusted actor from the trusted verifier.** The model proposes; deterministic code decides.

### Modules (`src/sweagent`)
| File | Responsibility |
|---|---|
| `agent.py` | Tool-use loop, budgets, loop detection, context compaction |
| `tools.py` | `list_dir read_file search_code edit_file write_file run_tests run_shell git_diff finish` |
| `sandbox.py` | Path confinement, command policy, env scrubbing, timeouts/rlimits |
| `workflow.py` | Snapshot → baseline → agent → verify → policy → PR |
| `github.py` | REST + git-over-HTTPS (stdlib only), token masking, draft PRs |
| `llm.py` | Provider interface + Anthropic client (retry/backoff, prompt caching) |
| `eval.py` | Benchmark harness with hidden tests |
| `scripted.py` | Deterministic LLM doubles for offline demo, CI and tests |
| `repomap.py` | AST symbol index exposed as the `repo_map` tool |
| `dashboard.py` | Static HTML dashboard of past runs |
| `mine.py` | Build benchmark tasks from real bug-fix commits |
| `doctor.py` | Preflight checks incl. one live API call |
| `trace.py`, `report.py` | Observability and run reports |

## Quick start

```bash
pip install -e ".[anthropic,dev]"
pytest                      # 93 tests, fully offline
sweagent demo               # end-to-end run with a scripted model, no API key

export ANTHROPIC_API_KEY=...
sweagent solve --repo ./my-project --issue-file issue.md
export GITHUB_TOKEN=...
sweagent solve --github owner/repo#12 --open-pr      # opens a DRAFT PR if verified
sweagent solve --repo . --issue-file issue.md --samples 3   # best-of-3, keep the best verified patch
sweagent eval --llm anthropic --out eval-results     # measure resolve rate with a real model
sweagent dashboard --runs sweagent-runs              # open dashboard.html
```

Every run writes `sweagent-runs/<run>/{report.md, patch.diff, trace.jsonl, result.json}`. Your original repo is never modified.

## Evaluation

`benchmarks/tasks/` has 10 tasks, from easy one-line bugs (t1-t4) to harder ones: two bugs in one class (t5 LRU cache), multi-file config precedence + shared mutable state (t6), stacked bugs in one function (t7), a deliberately vague report about money rounding (t8), a feature request with RFC 4180 edge cases (t9) and a path-traversal security bug (t10). Each has visible tests, **hidden held-out tests**, and a known-good oracle patch. A task counts as resolved only if the orchestrator verified the run **and** the hidden tests pass.

* `sweagent eval --llm oracle` replays the known-good patches. It scores 10/10, which validates the **harness** (tasks are solvable, hidden tests fail on the buggy code, verification works). It is *not* a measure of agent skill.
* `sweagent eval --llm anthropic` measures the real agent. **Run it with your key and paste your numbers here**; report them honestly, including failures.

| Model | Resolve rate | Mean steps | Mean tokens |
|---|---|---|---|
| _your run_ | _x/10_ | | |

### Real bugs from real projects (most credible)
```bash
git clone https://github.com/<org>/<project> && cd <project>
sweagent mine-task --repo . --fix-commit <sha> --issue-file bug_report.txt --out ../swe-agent/benchmarks/tasks/r1_<name>
```
Builds a task from a genuine bug-fix commit: the buggy parent as `repo/`, the fix's tests as hidden tests, the non-test diff as `fix.patch`. It is only accepted if hidden tests fail before and pass after the real fix. Aim for 10+ of these and report that number.

### Before your first real run
```bash
sweagent doctor --live    # checks git/pytest/SDK/keys and makes ONE tiny API call to confirm tool use works
```

## Safety model
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the threat model and design decisions, and [docs/INTERVIEW.md](docs/INTERVIEW.md) for talking points.

## Limitations (stated plainly)
* The sandbox is process-level; for untrusted repos run inside the provided Docker image (`--network none` if the model call is proxied).
* Test-driven: it needs an executable test command. Bugs without tests rely on the agent writing a regression test.
* Python-first defaults (`pytest`, `ast` syntax guard); other languages work via `--test-cmd`, without the syntax guard.
* The bundled benchmark is small; for rigorous claims run it on SWE-bench-Lite style tasks.

## Roadmap
SWE-bench Lite adapter · tree-sitter backend for non-Python repo maps · parallel (not sequential) candidate sampling · GitHub App webhook mode · cost tracking.
