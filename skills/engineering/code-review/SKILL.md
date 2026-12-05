---
name: code-review
description: 'Audit a diff, branch, or PR along two independent axes (spec compliance and engineering standards), attaching a concrete failure case and fix to every issue; or troubleshoot a bug, crash, flaky test, or latency regression using a reproduce-first loop. Use when asked to review code or PRs, hunt defects, debug failures, or investigate slowdowns.'
---

# Code Review and Troubleshooting

This skill supports two workflows:

- **Review**: evaluate a proposed change (patch, branch, or pull request) for defects and gaps.
- **Diagnose**: isolate why an observed defect happens and repair its underlying cause.

During a review, if you suspect a defect and can verify it quickly, use Diagnose step 1 to confirm
it.

**Follow repository policy first.** When `AGENTS.md`, `CONTRIBUTING.md`, a project review command,
or a dedicated reviewer role defines the review process, operate inside it. Do not modify files
during a review unless explicitly instructed to apply fixes.

## Review

### 1. Establish scope

- **Diff target**: use the base the user specified, or default to the merge-base with the default
  branch. Inspect `git diff --merge-base <base>` alongside untracked files via
  `git ls-files --others --exclude-standard` (or `gh pr diff <n>` / `git diff <base>...<head>`
  when reviewing a PR). Inspect commit history with `git log --oneline <base>..HEAD`. Stop and
  report if the base ref is invalid or no changes exist.
- **Specification**: locate the linked issue, PR description, branch plan/spec, or user prompt. If
  none exists, note "no spec" on the Spec axis rather than guessing intent.
- **Repository standards**: gather `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, style docs, rule
  directories, and linter configs. Omit checks already enforced automatically by lint or format
  tools.

### 2. Preserve an independent perspective

Reviewing your own reasoning carries the same blind spots that produced the code. Whenever you
authored or designed the change and subagents are available, delegate the review to a clean
subagent given only the diff command, spec path, standards files, and this skill, never your own
narrative summary. For substantial diffs (~300+ modified lines), split Spec and Standards across
two parallel subagents. If subagents are unavailable, state that limitation and read the actual
diff directly rather than relying on recollection.

### 3. Evaluate both axes independently

**Spec axis: does the change match what was requested?**

- Mark each requirement as satisfied, incomplete, or absent, quoting the exact spec clause.
- Flag unrequested behavior changes (scope drift).
- Identify requirements that are present in code yet behave incorrectly.

**Standards axis: does the implementation meet engineering quality bars?**

- **Correctness**: inaccurate results, uncaught errors or rejected promises, boundary/off-by-one
  slips, empty/oversized/non-ASCII inputs, timezone mishandling, partial writes, concurrency races,
  and non-idempotent retries.
- **Security**: command, SQL, or HTML injection; path traversal; leaked credentials in source or
  logs; unvalidated external or model-generated input.
- **Architecture**: duplicated state ownership, validation placed in the wrong layer, copy-pasted
  logic, pass-through wrappers, and unused configurability. Raise only issues that risk defects or
  impede upcoming changes.
- **Test quality**: untested branches, weakened assertions, tests that pass even if the feature is
  stripped out, circular expected-value calculations, and mocks of internal modules.
- **Repo rules**: reference the exact standard file and rule violated.
- **Code smells**: subjective heuristics overridden by explicit repo rules; consult
  [references/smells.md](references/smells.md).

Report the Spec and Standards axes separately without merging or cross-ranking them. An
implementation can be spotless stylistically while missing the spec, or satisfy every requirement
while breaking repository conventions.

### 4. Substantiate every issue

Validate each candidate finding before including it:

1. **Concrete failure case**: specify an exact input or state and the resulting broken behavior. If
   you cannot construct one, omit the item or phrase it as an open question.
2. **Re-verify against source**: inspect callers and existing tests to confirm the bug is actually
   reachable and uncovered.
3. **Verify cheaply when possible**: if a quick test or command can demonstrate the issue within a
   minute, run it and tag the finding `confirmed`; otherwise tag it `suspected`.
4. **Actionable remedy**: supply concrete code or an exact edit instead of vague suggestions like
   "consider checking this".
5. **Calibrated severity**:
   - **must-fix**: data corruption or loss, security vulnerability, normal-path crash or wrong
     output, or an unfulfilled core requirement.
   - **high**: wrong behavior on a realistic edge case, or fragile logic lacking test coverage.
   - **medium**: narrow edge case or structural flaw likely to introduce future defects.
   - **low**: readability, naming, or minor smells.

Run a skeptical second check (preferably in a fresh subagent) on all `must-fix` and `high` items
to attempt refutation against the code; keep only findings that hold up.

### 5. Output format

```markdown
## Spec

- [must-fix] src/uploader.js:28: spec requires "abort upload after 3 failed retries", but the
  while-loop has no cap. Scenario: when the endpoint returns 503, the worker loops indefinitely.
  Fix: track attempt count, exit after attempt 3, and surface the last error.

## Standards

- [must-fix, confirmed] src/uploader.js:49: retry re-submits a chunk the backend already accepted.
  Scenario: response times out after server commit, causing duplicate chunk records.
  Fix: attach a per-chunk idempotency token and deduplicate on the server.
- [low] src/uploader.js:12: `buf2` obscures its role. Fix: rename to `queuedChunk`.

Summary: 1 spec, 2 standards findings. Worst spec issue: unbounded retry loop. Worst standards
issue: duplicate chunk writes on retry.
```

Reporting zero issues is completely fine; never invent filler findings.

## Diagnose

### 1. Establish a fast reproducer first

Invest most of your upfront effort here. Before theorizing from source code, create a single
command that exhibits the reported failure and flips cleanly between failing and passing. Work
through options roughly in this order:

1. A focused failing test at a seam hitting the faulty path.
2. A CLI execution against a minimal fixture compared to expected output.
3. A scripted HTTP call against a live server instance.
4. A headless browser check asserting DOM, console, or network state.
5. Replaying a recorded payload, request, or log entry through the target code.
6. A tiny standalone script invoking the failing function with real inputs.
7. A randomized/property loop for intermittent failures.
8. `git bisect run <cmd>` whenever a clean historical commit is available.
9. Differential execution: feed identical input to working vs broken versions/configs and diff.

Aim for a loop that is **quick** (seconds), **specific** (checks the actual defect rather than
mere exit status), and **repeatable** (pinned clock, fixed PRNG seed, isolated temp paths and
network). For intermittent bugs, amplify failure odds (100x iterations, parallel runs, added
contention) until it triggers reliably. If manual UI clicks are unavoidable, script interactive
prompts that emit parseable `KEY=VALUE` lines.

If no reproducer can be constructed, halt and report transparently: document what you attempted and
request access to a reproducing environment, sanitized logs/captures, or approval for temporary
logging. Never speculate on fixes without a reproducer.

Scrub sensitive values from all printed commands, logs, and outputs (`<REDACTED>`); supply
credentials exclusively through environment variables.

### 2. Verify and shrink the reproducer

Ensure the loop triggers the exact reported issue rather than an unrelated nearby error. Then
strip away parameters, configuration, and setup steps incrementally, re-running each time, until
every remaining element is essential.

### 3. Form testable hypotheses

List 3-5 prioritized hypotheses before running experiments. Each hypothesis needs an explicit
falsifiable prediction: "If cause X holds, altering Y will eliminate the symptom." Refine or
discard any conjecture that lacks a concrete prediction. Share the ranked list when the user is
present; proceed immediately if working unattended.

### 4. Test one factor at a time

Start with a debugger or REPL, falling back to surgical logs at module boundaries that separate
competing hypotheses. Avoid blanket logging and grepping. Mark temporary log statements with a
single unique tag (`[DBG-7c1e]`) for effortless removal. For latency or throughput regressions,
capture a baseline first (timings, flamegraph, query plan) before bisecting.

### 5. Repair the underlying cause

- Locate the **earliest** point where invalid state or wrong behavior originates. Decide whether
  the triggering state is valid input: if valid, fix the consumer; if impossible by invariant,
  guarding at the crash site merely masks the flaw; trace backward to whatever created that state.
  Watch out for band-aid guards, blind retries, swallowed exceptions, and silent clamping.
- **Check siblings**: scan the codebase for the same defect pattern and repair all instances.
- **Write the regression test first** at a realistic seam. Confirm it fails, implement the repair,
  confirm it passes, and re-run the original reproducer. If no testable seam exists, record that
  as a design limitation.
- **Break deadlocks early**: after two unsuccessful fix attempts resting on the same assumption,
  pause, state that assumption explicitly in one line, and verify it directly before trying again.

### 6. Verify cleanup and summarize

- Confirm both the original reproducer and the new regression test pass (or explain the missing
  seam).
- Verify zero occurrences of the temporary debug tag remain and remove any throwaway scripts.
- Summarize the verified root cause (identifying which hypothesis won), the supporting evidence,
  the implemented fix, and one permanent diagnostic signal (log entry, assertion, or metric) that
  would surface the issue immediately next time.
