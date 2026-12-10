<div align="center">

# 🛠️ sweagent

### An autonomous software engineering agent that fixes GitHub issues, and proves the fix before it ships

**Investigates code · reproduces bugs · edits files · runs tests · opens verified draft PRs**

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-93%20passing-brightgreen)
![LLM](https://img.shields.io/badge/LLM-Claude%20tool%20use-d97757)
![Runtime deps](https://img.shields.io/badge/runtime%20deps-model%20SDK%20only-blue)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

<!-- Add your CI badge once the repo is public:
![CI](https://github.com/YOUR_USER/swe-agent/actions/workflows/ci.yml/badge.svg) -->

![demo](docs/assets/demo.gif)

</div>

---

## Contents

[Overview](#-overview) · [Architecture](#-architecture) · [Pipeline](#-the-pipeline-end-to-end) · [Agent loop](#-the-agent-loop) · [Tools](#-tools) · [Verification](#-verification-the-core-idea) · [Safety](#-safety-model-defence-in-depth) · [Best-of-N](#-best-of-n-sampling) · [Evaluation](#-evaluation) · [Quick start](#-quick-start) · [Project layout](#-project-layout) · [Limitations](#-limitations) · [Roadmap](#-roadmap)

---

## 📌 Overview

Most "AI coding" demos stop at *the model wrote a patch*. This project is about everything that has to be true **before you can trust the patch**.

Give it an issue. It will:

1. **Orient** itself in an unfamiliar repository (symbol map, search, file reads)
2. **Reproduce** the failure by running the tests
3. **Diagnose** the root cause and make the smallest correct edit
4. **Verify** by re-running the suite and writing a regression test
5. **Hand over** a patch, a report and (optionally) a **draft pull request**

> **The key idea:** the model is *untrusted*. It proposes changes inside a sandbox; separate deterministic code re-runs the tests, checks the evidence and decides whether the change may leave the machine. "The agent says tests pass" is a *claim*, never *proof*.

<details>
<summary><b>Example session</b> (illustrative output)</summary>

```text
$ sweagent solve --github acme/api#128 --open-pr
cloning acme/api ... baseline: 1 failing test
  → repo_map
  → search_code  "def apply_discount"
  → read_file    shop/pricing.py
  → edit_file    shop/pricing.py
  → run_tests    ✓ 3 passed
VERIFIED | steps=7 | evidence: baseline tests were failing and now pass
draft PR: https://github.com/acme/api/pull/131
```
</details>

### At a glance

| | |
|---|---|
| **10** sandboxed tools | `repo_map`, `search_code`, `read_file`, `edit_file`, `run_tests` and more |
| **6** verification gates | every one must pass before a PR can be opened |
| **6** sandbox layers | plus an optional Docker boundary |
| **10** benchmark tasks | with **held-out hidden tests** and a mining tool for real bugs |
| **93** offline tests | the whole pipeline runs in CI without an API key (scripted model) |
| **0** runtime dependencies | beyond the model SDK; GitHub client uses only the standard library |

### Why this is not "a ChatGPT wrapper"

| Concern | What this project does |
|---|---|
| **Autonomy** | A real tool-use loop: orient → reproduce → diagnose → fix → verify |
| **Trust** | The agent has **no push capability**. An orchestrator re-runs the tests and applies policy before any PR |
| **Anti reward-hacking** | Editing or deleting existing tests fails verification; git history commands are blocked |
| **Proof of fix** | Fail-to-pass evidence required: a new test must fail on the original code and pass on the fix |
| **Reliability** | Step and token budgets, loop detection, context compaction, recoverable tool errors, API retry with backoff |
| **Measurement** | Benchmark with hidden tests, resolve rate, steps, tokens; harness validated by oracle patches |
| **Observability** | JSONL trace of every model and tool call, Markdown report, patch, HTML dashboard |

---

## 🏗️ Architecture

Two zones with a hard boundary between them: a **trusted orchestrator** made of ordinary deterministic code, and an **untrusted agent loop** driven by the model.

```mermaid
flowchart TB
    subgraph IN["📥 INPUTS"]
        direction LR
        CLI["CLI<br/>solve · eval · demo"]
        GHI["GitHub issue<br/>owner/repo#N"]
    end

    subgraph PREP["🛡️ ORCHESTRATOR, part 1 · workflow.py · TRUSTED"]
        direction LR
        WS["Isolated git workspace<br/>copy of your repo + base SHA"]
        BASE["Baseline<br/>test run"]
        WS --> BASE
    end

    subgraph AG["🤖 AGENT LOOP · agent.py · UNTRUSTED, model-driven"]
        direction LR
        LLM["LLM · Claude<br/>tool use"]
        TOOLS["10 tools"]
        SBX["🔒 Sandbox · sandbox.py<br/>paths · commands · env<br/>timeouts · rlimits"]
        LLM <--> TOOLS
        TOOLS --> SBX
    end

    subgraph VERIFY["🛡️ ORCHESTRATOR, part 2 · workflow.py · TRUSTED"]
        direction LR
        VER["Independent re-verification<br/>+ 6 policy gates"]
        GATE{"All gates<br/>pass?"}
        VER --> GATE
    end

    GH["🐙 GitHub<br/>push branch + DRAFT PR"]
    ART["📄 Artifacts<br/>report.md · patch.diff<br/>trace.jsonl · dashboard"]

    IN --> PREP
    PREP --> AG
    AG --> VERIFY
    GATE -- "yes, verified" --> GH
    GATE -- "no, reasons listed" --> ART
    GH --> ART

    classDef trusted fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef untrusted fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef neutral fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    class WS,BASE,VER,GATE trusted
    class LLM,TOOLS,SBX untrusted
    class GH,ART,CLI,GHI neutral
    style PREP fill:#f0fdf4,stroke:#16a34a
    style VERIFY fill:#f0fdf4,stroke:#16a34a
    style AG fill:#fef2f2,stroke:#dc2626
    style IN fill:#f0f9ff,stroke:#0284c7
```

| Zone | Code | Responsibility | Trust |
|---|---|---|---|
| **Orchestrator** | `workflow.py` | Snapshot repo, run baseline, run agent, re-verify, decide, open PR | ✅ deterministic |
| **Agent loop** | `agent.py`, `tools.py` | Model ↔ tools conversation with budgets and guardrails | ⚠️ untrusted |
| **Sandbox** | `sandbox.py` | Confines every file and command the model touches | 🔒 enforcement |
| **GitHub** | `github.py` | Issues, branch push, draft PR (stdlib only, tokens masked) | ✅ orchestrator only |
| **Observability** | `trace.py`, `report.py`, `dashboard.py` | Audit trail, run report, HTML dashboard | 📄 read-only outputs |

---

## 🔄 The pipeline, end to end

```mermaid
flowchart LR
    S1["<b>1 · Intake</b><br/>issue text or<br/>GitHub issue"] --> S2["<b>2 · Isolate</b><br/>copy repo, branch,<br/>record base SHA"]
    S2 --> S3["<b>3 · Baseline</b><br/>run tests,<br/>capture failures"]
    S3 --> S4["<b>4 · Agent loop</b><br/>orient, reproduce,<br/>fix, add test"]
    S4 --> S5["<b>5 · Re-verify</b><br/>re-run suite,<br/>apply 6 gates"]
    S5 --> S6{"<b>6 · Verified?</b>"}
    S6 -- yes --> S7["<b>7a · Draft PR</b><br/>commit, push,<br/>open draft"]
    S6 -- no --> S8["<b>7b · Report only</b><br/>problems listed,<br/>nothing pushed"]
    S7 --> S9["<b>8 · Artifacts</b><br/>report · patch<br/>trace · result"]
    S8 --> S9

    style S4 fill:#fee2e2,stroke:#dc2626
    style S5 fill:#dcfce7,stroke:#16a34a
    style S6 fill:#dcfce7,stroke:#16a34a
    style S7 fill:#dbeafe,stroke:#2563eb
```

| # | Stage | What happens | Why it matters |
|---|---|---|---|
| 1 | **Intake** | Issue text from a file, flag, or fetched from GitHub (`--github owner/repo#N`, repo is cloned) | Same entry point for local and remote work |
| 2 | **Isolate** | Repo is **copied** into a run directory, committed as a baseline snapshot, branch created, **base SHA recorded** | Your repo is never modified; diffs can't be forged by rewriting history |
| 3 | **Baseline** | Test command runs before any change | Shows the agent the failure and gives the verifier its "before" |
| 4 | **Agent loop** | Model uses tools until it calls `finish` or hits a budget | The only untrusted stage |
| 5 | **Re-verify** | Orchestrator re-runs the suite itself and evaluates every gate | Never trusts the agent's own report |
| 6 | **Decide** | Verified only if **no** gate reported a problem | Single, explainable decision |
| 7 | **Ship or explain** | Verified → commit, push, **draft** PR. Otherwise → report with reasons | Humans stay in the loop |
| 8 | **Artifacts** | `report.md`, `patch.diff`, `trace.jsonl`, `result.json` | Full audit trail; feeds the dashboard |

---

## 🤖 The agent loop

How one run of the model-driven stage actually works:

```mermaid
sequenceDiagram
    autonumber
    participant O as Orchestrator
    participant A as Agent loop
    participant L as LLM (Claude)
    participant T as Tools + Sandbox

    O->>A: task prompt = issue + baseline test output
    loop until finish, or step / token budget is hit
        A->>L: messages + tool schemas (prompt-cached prefix)
        L-->>A: reasoning text + tool_use blocks
        A->>T: execute each tool call
        T-->>A: observation (errors returned as text, never raised)
        Note over A: compact old results<br/>detect repeated actions<br/>track tokens
    end
    L-->>A: finish(summary)
    A-->>O: AgentResult (a claim, not proof)
    O->>T: re-run the test suite independently
    O->>O: evaluate the 6 verification gates
```

### Loop states and exit conditions

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Thinking
    Thinking --> Acting: tool calls
    Acting --> Thinking: observations
    Acting --> Thinking: 3x same action, nudge
    Thinking --> Nudged: no tool call
    Nudged --> Thinking: reminder sent
    Thinking --> GaveUp: no tool call again
    Thinking --> OutOfBudget: step or token limit
    Acting --> Finished: finish succeeded
    Finished --> [*]
    GaveUp --> [*]
    OutOfBudget --> [*]
```

### Built-in guardrails

| Failure mode | Defence |
|---|---|
| Endless exploration | Hard step limit (default 30) and token budget |
| Repeating itself | 3 identical actions in a row → corrective message |
| Context bloat | Only the 6 newest tool results stay verbatim; older ones are compacted |
| Tool error or bad arguments | Returned to the model as an `ERROR:` observation so it can recover, never a crash |
| Stops without finishing | One nudge, then the run ends as not verified |
| Rate limits / network blips | Exponential backoff with jitter; stable prefix is prompt-cached to cut cost |

---

## 🧰 Tools

Small, orthogonal tools with strict JSON schemas. Every path goes through the sandbox.

| Tool | Purpose | Safety detail |
|---|---|---|
| `repo_map` | Symbol overview: every Python file with classes, signatures, line numbers | AST-based, bounded output |
| `list_dir` | Directory tree | Skips `.git`, caches, `node_modules` |
| `search_code` | Regex search → `file:line: match` | Capped at 60 hits |
| `read_file` | Numbered lines, ranges supported | Max 400 lines per call |
| `edit_file` | Replace **exactly one** match | Ambiguous or missing match is rejected; edits that break Python syntax are rolled back |
| `write_file` | Create or overwrite (new tests, new files) | Syntax-checked for `.py`; `.git` is write-protected |
| `run_tests` | Run the suite or a subset | Timeout, rlimits, scrubbed environment |
| `run_shell` | Sandboxed shell command | Denylist policy, timeout |
| `git_diff` | Show changes so far | Read-only |
| `finish` | Declare completion with a summary | Ends the loop; still needs verification |

---

## ✅ Verification: the core idea

After the agent finishes, the orchestrator evaluates **every** gate and collects **all** problems, so a rejected run tells you exactly why.

```mermaid
flowchart TD
    A["Agent calls finish"] --> G
    subgraph G["Six gates, all evaluated"]
        direction TB
        G1["1 · Agent finished cleanly<br/>not a step or token limit"]
        G2["2 · Patch is not empty"]
        G3["3 · No existing test was<br/>modified or deleted"]
        G4["4 · Diff within size limit"]
        G5["5 · Full suite is green<br/>orchestrator re-ran it"]
        G6["6 · Fail-to-pass evidence"]
        G1 ~~~ G2 ~~~ G3 ~~~ G4 ~~~ G5 ~~~ G6
    end
    G --> D{"Any problem<br/>reported?"}
    D -- none --> OK["✅ VERIFIED<br/>eligible for a draft PR"]
    D -- some --> NO["❌ NOT VERIFIED<br/>every problem listed in report.md"]

    style OK fill:#dcfce7,stroke:#16a34a
    style NO fill:#fee2e2,stroke:#dc2626
```

### Gate 6: fail-to-pass evidence

A green test suite proves little: it may have been green before, or the agent may have added a test that passes either way. So the verifier demands proof that the change fixes something:

```mermaid
flowchart TD
    B{"Was the baseline<br/>suite failing?"}
    B -- yes --> E1["✅ Evidence: failing tests<br/>now pass"]
    B -- no --> N{"Did the agent add<br/>new test files?"}
    N -- no --> R1["❌ Rejected: no regression<br/>evidence at all"]
    N -- yes --> C["Materialise the BASE commit in a temp dir<br/>(git archive), drop in only the new tests,<br/>run them"]
    C --> D{"Do they fail<br/>on the original code?"}
    D -- yes --> E2["✅ Evidence: test fails before<br/>the fix, passes after"]
    D -- no --> R2["❌ Rejected: vacuous test,<br/>passes with or without the fix"]

    style E1 fill:#dcfce7,stroke:#16a34a
    style E2 fill:#dcfce7,stroke:#16a34a
    style R1 fill:#fee2e2,stroke:#dc2626
    style R2 fill:#fee2e2,stroke:#dc2626
```

### Reward-hacking guards

| The agent might… | What stops it |
|---|---|
| Edit a failing test so it passes | Gate 3: modified or deleted existing tests fail verification (new tests are fine) |
| Add a test that proves nothing | Gate 6: new tests must fail on the original code |
| Hide changes with `git commit` or `git reset` | Those commands are blocked, and the diff is taken against the **recorded base SHA**, not `HEAD` |
| Claim success without evidence | `finish` is only a claim; the orchestrator re-runs everything |
| Produce a huge, unreviewable diff | Gate 4: size limit (default 400 lines) |

---

## 🔒 Safety model: defence in depth

Every model-chosen action passes through six layers. For untrusted repositories, the whole process should run inside the provided Docker image, which is the real security boundary.

```mermaid
flowchart TB
    M["Model-chosen action"]
    subgraph DOCKER["🐳 Docker container · recommended outer boundary"]
        direction TB
        L1["<b>1 · Path confinement</b> · realpath must stay inside the workspace, symlinks resolved"]
        L2["<b>2 · Protected .git</b> · no writes, no history commands"]
        L3["<b>3 · Command denylist</b> · sudo, pipe-to-shell, push, env dump, raw disk"]
        L4["<b>4 · Scrubbed env</b> · TOKEN / KEY / SECRET variables never reach subprocesses"]
        L5["<b>5 · Timeout + rlimits</b> · whole process group killed, CPU and memory caps"]
        L6["<b>6 · Output truncation</b> · head + tail keeps the context window safe"]
        L1 --> L2 --> L3 --> L4 --> L5 --> L6
    end
    OBS["Observation returned to the model"]
    M --> DOCKER --> OBS

    style DOCKER fill:#f0f9ff,stroke:#0284c7
    style M fill:#fee2e2,stroke:#dc2626
    style OBS fill:#dcfce7,stroke:#16a34a
```

Plus two structural protections: the agent has **no push tool** (only the orchestrator talks to GitHub, with tokens passed via a one-off git header and masked in errors), and PRs are always opened as **drafts**.

> **Honest limit:** a denylist is not a security boundary against a determined attacker. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full threat model.

---

## 🎲 Best-of-N sampling

Run `--samples N` to trade tokens for reliability: even a modest per-attempt success rate compounds.

```mermaid
flowchart LR
    I["Issue"] --> A1["Attempt 1<br/>own workspace"]
    I --> A2["Attempt 2<br/>own workspace"]
    I --> A3["Attempt N<br/>own workspace"]
    A1 --> V["Each attempt<br/>independently verified"]
    A2 --> V
    A3 --> V
    V --> R["Rank<br/>1 verified first<br/>2 green tests<br/>3 smaller diff<br/>4 fewer steps"]
    R --> W["🏆 Winner"]
    W --> PR["Draft PR<br/>(winner only, and only<br/>if it is verified)"]
```

Attempts currently run one after another; running them in parallel is on the roadmap.

---

## 📊 Evaluation

A benchmark is only credible if the agent can't see the answer key. Each task has **hidden tests** the agent never sees.

```mermaid
flowchart LR
    T["Task folder<br/>repo/ · issue.md<br/>hidden/ · oracle.json"] --> S["solve() on a copy<br/>agent sees repo + issue only"]
    S --> V{"Verified by<br/>the orchestrator?"}
    S --> H["Copy hidden tests in<br/>and run them"]
    V --> RES{"Verified AND<br/>hidden tests pass?"}
    H --> RES
    RES -- yes --> OK["✅ Resolved"]
    RES -- no --> NO["❌ Not resolved"]
    OK --> M["📈 resolve rate · steps<br/>tokens · wall time"]
    NO --> M
```

### The 10 bundled tasks

| Task | Difficulty | What makes it hard |
|---|---|---|
| `t1_pagination` | Easy | Off-by-one on 1-indexed pages |
| `t2_mutable_default` | Easy | Shared mutable default argument |
| `t3_duration_parser` | Easy | Parser stops after the first token |
| `t4_empty_report` | Easy | Crash on empty data across two files |
| `t5_lru_cache` | Medium | Two interacting bugs in one class |
| `t6_config_merge` | Medium | Multi-file: precedence order + shallow merge + shared mutable state |
| `t7_business_days` | Medium | Two stacked bugs in one function |
| `t8_invoice_rounding` | Hard | Deliberately **vague** report; float vs `Decimal` money rounding |
| `t9_csv_report` | Hard | **Feature request** with RFC 4180 quoting edge cases |
| `t10_safe_join` | Hard | **Security** bug: prefix-matching path check and symlinks |

A task is **valid** only if its hidden tests fail on the buggy code (checked by `tests/test_eval.py`).

### What the numbers mean

* `sweagent eval --llm oracle` replays known-good patches. It scores 10/10, which validates the **harness**. It is *not* a measure of agent skill.
* `sweagent eval --llm anthropic` measures the real agent. Run it with your key and record your own numbers here:

| Model | Resolve rate | Mean steps | Mean tokens |
|---|---|---|---|
| _your run_ | _x/10_ | | |

### Real bugs from real projects

```mermaid
flowchart LR
    R["Real repo<br/>+ bug-fix commit F"] --> P["Parent commit P<br/>(the buggy code)"]
    R --> TF["Tests added or changed by F"]
    R --> SF["Non-test diff of F"]
    P --> RP["repo/<br/>shown to the agent"]
    TF --> HD["hidden/<br/>held-out tests"]
    SF --> FP["fix.patch<br/>proves it is solvable"]
    RP --> CHK{"Hidden tests fail on P<br/>and pass with fix.patch?"}
    HD --> CHK
    FP --> CHK
    CHK -- yes --> OKK["✅ Valid benchmark task"]
    CHK -- no --> BAD["❌ Rejected"]
```

```bash
sweagent mine-task --repo ./project --fix-commit <sha> --issue-file bug_report.txt \
                   --out benchmarks/tasks/r1_project_bug
```

---

## 🚀 Quick start

```bash
pip install -e ".[anthropic,dev]"
pytest                          # 93 tests, fully offline
sweagent demo                   # complete run with a scripted model, no API key needed
```

With a real model:

```bash
export ANTHROPIC_API_KEY=...
sweagent doctor --live          # preflight: checks setup and makes ONE tiny API call
sweagent solve --repo ./my-project --issue-file issue.md
```

<details>
<summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `sweagent demo` | Offline end-to-end demo with a scripted model |
| `sweagent doctor [--live]` | Preflight checks; `--live` makes one real API call |
| `sweagent solve --repo . --issue-file issue.md` | Fix an issue in a local repo |
| `sweagent solve --repo . --issue-file issue.md --samples 3` | Best-of-3, keep the best verified patch |
| `sweagent solve --github owner/repo#12 --open-pr` | Clone, fix, verify, open a **draft** PR (needs `GITHUB_TOKEN`) |
| `sweagent eval --llm oracle` | Validate the benchmark harness (no API key) |
| `sweagent eval --llm anthropic` | Measure the real agent's resolve rate |
| `sweagent mine-task --repo . --fix-commit <sha> ...` | Build a benchmark task from a real bug fix |
| `sweagent dashboard --runs sweagent-runs` | Static HTML dashboard of past runs |

Useful flags for `solve`: `--max-steps`, `--test-cmd`, `--allow-test-edits`, `--quiet`, `--out`.
</details>

### What a run leaves behind

Your original repo is **never modified**. Each run gets its own folder:

```text
sweagent-runs/20261210-114900-fix-discount-bug/
├── workspace/      # isolated copy the agent worked in
├── trace.jsonl     # every model call and tool call, timestamped
├── patch.diff      # the proposed change
├── report.md       # status, problems, tool usage, tokens, patch
└── result.json     # machine-readable outcome (feeds the dashboard)
```

![dashboard](docs/assets/dashboard.png)

---

## 🗂️ Project layout

```text
swe-agent/
├── src/sweagent/
│   ├── workflow.py     # orchestrator: snapshot → baseline → agent → verify → PR, best-of-N
│   ├── agent.py        # tool-use loop, budgets, loop detection, context compaction
│   ├── tools.py        # the 10 tools
│   ├── sandbox.py      # path confinement, command policy, env scrubbing, limits
│   ├── llm.py          # provider interface + Anthropic client (retry, prompt caching)
│   ├── github.py       # REST + git over HTTPS, draft PRs, token masking
│   ├── repomap.py      # AST symbol index behind the repo_map tool
│   ├── prompts.py      # system prompt and task prompt
│   ├── eval.py         # benchmark harness with hidden tests
│   ├── mine.py         # build tasks from real bug-fix commits
│   ├── scripted.py     # deterministic model doubles (demo, CI, tests)
│   ├── dashboard.py    # static HTML dashboard
│   ├── doctor.py       # preflight checks
│   ├── trace.py        # JSONL tracing
│   ├── report.py       # Markdown run report
│   └── cli.py          # command line interface
├── tests/              # 93 offline tests
├── benchmarks/tasks/   # 10 tasks: repo/ hidden/ issue.md oracle.json
├── examples/demo/      # the offline demo project
├── docs/               # ARCHITECTURE · INTERVIEW · RESUME_AND_POST · ACTION_PLAN
├── Dockerfile          # isolation for untrusted repos
└── .github/workflows/  # CI: lint, tests, offline demo + oracle benchmark
```

<details>
<summary><b>Design decisions and trade-offs</b></summary>

* **Orchestrator / agent split.** LLM self-reports are unreliable, so the probabilistic proposer is paired with a deterministic verifier.
* **Copy-based workspace** (simple and safe) rather than git worktrees (faster on huge repos).
* **Errors as observations.** Tool failures become readable text so the model can self-correct instead of crashing the run.
* **`edit_file` needs a unique match and valid syntax.** This removes most blind-edit corruption.
* **Scripted model doubles.** The entire pipeline is testable and demo-able offline and deterministically, so CI never needs an API key.
* **stdlib-only GitHub client** (zero extra dependencies) rather than a heavier library.
* **Single-agent loop** over planner/executor multi-agent, for debuggability; best-of-N adds robustness without extra architecture.

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
</details>

---

## ⚠️ Limitations

Stated plainly, because they matter:

* The sandbox is **process-level**. For untrusted repositories, run inside the Docker image.
* It is **test-driven**: it needs an executable test command, and Python is the first-class language (`pytest`, syntax guard, repo map). Other languages work via `--test-cmd` without the syntax guard and symbol map.
* The bundled benchmark is small. For rigorous claims, add real mined bugs and report your own numbers.
* The live model path has to be validated on your machine with `sweagent doctor --live`.

## 🗺️ Roadmap

- [ ] SWE-bench Lite adapter
- [ ] tree-sitter backend so the repo map covers JavaScript, TypeScript, Go
- [ ] Parallel best-of-N sampling and per-run cost tracking
- [ ] Retrieval (BM25 / embeddings) for locating code from issue text
- [ ] GitHub App webhook mode and responding to PR review comments

## 📚 Docs

| Doc | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Threat model, verification design, trade-offs |
| [docs/INTERVIEW.md](docs/INTERVIEW.md) | Pitch, likely questions, demo script |
| [docs/RESUME_AND_POST.md](docs/RESUME_AND_POST.md) | Resume bullets and LinkedIn post templates |
| [docs/ACTION_PLAN.md](docs/ACTION_PLAN.md) | What to do next, in order |

> 🖼️ Every diagram above is also pre-rendered as a PNG in [`docs/assets/diagrams/`](docs/assets/diagrams) for slides, LinkedIn posts and PDFs.

## 📄 License

MIT
