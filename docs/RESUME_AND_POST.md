# Resume + LinkedIn drafts

Replace every [bracket] with a number from YOUR own eval run. Delete any claim you can't back up.

## Resume entry

**Software Engineering Agent** | Python, Claude API (tool use), GitHub REST/Git, Docker, GitHub Actions  | github.com/[you]/swe-agent
* Built an autonomous issue-fixing agent (tool-calling loop, 10 sandboxed tools) that reproduces bugs, patches code and opens draft PRs; resolves [X]% of a [N]-task benchmark with held-out tests at ~$[Y]/task.
* Designed a trusted-orchestrator architecture: independent re-verification with fail-to-pass evidence, a test-tampering guard and diff limits gate every PR; added best-of-N sampling that lifted resolve rate from [A]% to [B]%.
* Hardened execution (path confinement, command policy, secret-scrubbed env, timeouts/rlimits, Docker) and shipped 93 offline tests with a CI matrix on Python 3.10-3.13.
* [Optional, only if true] Contributed [N] merged PRs to [project] using the agent with human review.

Short version (one line for tight resumes):
Autonomous GitHub issue-fixing agent in Python: [X]% resolve rate on a hidden-test benchmark; verifier-gated draft PRs; sandboxed execution; CI + Docker.

## LinkedIn post (about 150 words)

I built a coding agent that fixes GitHub issues end to end, and the most useful thing I learned is that the model is the easy part.

The agent reads the repo, reproduces the bug, edits code and runs the tests. But I don't trust its "tests pass!" claim. A separate verifier re-runs everything, and it rejects any patch that edits existing tests to go green.

Results on my [N]-task benchmark with hidden tests: [X]% resolved. Sampling 3 attempts and keeping the best verified patch moved it to [B]%.

Where it failed: [one honest failure and what you changed because of it].

Stack: Python, Claude tool use, Docker, GitHub Actions. Code and demo: [link]

#AIEngineering #LLM #SoftwareEngineering

## Recruiter message template
Hi [Name], I'm applying for [role]. I built an autonomous coding agent ([link]) that resolves [X]% of a held-out-test benchmark, with a verifier that blocks test tampering before any PR. Happy to walk through the architecture in 15 minutes.
