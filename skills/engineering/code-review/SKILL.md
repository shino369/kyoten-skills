---
name: code-review
description: 'Review a diff, branch, or PR on two separate axes (spec and standards), with a failure scenario and a fix for every finding; or diagnose a bug, crash, failing or flaky test, or slowdown with a reproduce-first loop. Use when asked to review code or a PR, hunt for bugs, debug, or find why something fails or is slow.'
---

# Code Review and Diagnosis

Two modes:

- **Review**: find what is wrong in a change (a diff, a branch, a PR).
- **Diagnose**: find why a known symptom happens, then fix its root cause.

A review that suspects a bug confirms it with Diagnose step 1 when the check is cheap.

**The repository's own procedure comes first.** If AGENTS.md, CONTRIBUTING.md, or a review command
or reviewer role defines how reviews run, use it; this skill is the method inside it. Never edit
code during a review unless you were asked to fix.

## Review

### 1. Pin the scope

- **Base**: what the user named; otherwise the merge-base with the default branch. Diff:
  `git diff --merge-base <base>`, plus untracked files from `git ls-files --others
--exclude-standard` (or `gh pr diff <n>` / `git diff <base>...<head>` for a PR). Commits:
  `git log --oneline <base>..HEAD`. If the base does not resolve or the diff is empty, stop and say
  so.
- **Spec**: the issue or PR description linked from the commits, a plan or spec file for this
  branch, or the user's request. If there is none, the Spec axis says "no spec"; do not invent one.
- **Standards**: AGENTS.md, CLAUDE.md, CONTRIBUTING.md, coding-standards files, rules folders, and
  lint configs. Skip anything a linter or formatter already enforces.

### 2. Review with fresh eyes

A reviewer who saw the author's reasoning shares its blind spots. If you wrote or planned the
change and your harness can start a subagent, give it only the diff command, the spec location, the
standards files, and this skill, never your summary of the change. For a large diff (roughly 300+
changed lines), run the two axes as two separate subagents. Without subagents, say so, and review
from the diff on disk, not from memory.

### 3. Check both axes

**Spec axis: does it do what was asked?**

- Each requirement: met, partial, or missing. Quote the spec line.
- Behavior nobody asked for (scope creep).
- Implemented, but wrong.

**Standards axis: is it built the way this repo builds things?**

- **Bugs**: wrong output, unhandled errors and rejections, off-by-one, empty, huge, or non-ASCII
  input, time zones, partial failure, races, retries that repeat an effect.
- **Security**: shell, SQL, or HTML injection; path traversal; secrets in code or logs; trusting
  external data, including model output.
- **Design**: state with two owners, validation in the wrong layer, duplicated logic, layers that
  only forward, options nobody needs. Flag only what will cause bugs or block the next change.
- **Tests**: new branches without tests, loosened assertions, tests that still pass with the code
  removed, expected values recomputed the way the code does, mocks of the repo's own modules.
- **Documented standards**: cite the file and the rule.
- **Smells**: judgment calls, and the repo's documented standards override them. See
  [references/smells.md](references/smells.md).

Keep the two axes separate in the report; do not merge or rerank across them. A change can follow
every standard and still build the wrong thing, or do exactly what was asked and break conventions.

### 4. Prove every finding

For each candidate, before you write it down:

1. **Failure scenario**: concrete input or state, then the wrong result. If you cannot write one,
   drop the finding or list it as a question.
2. **Check it against the code** once more: the callers, and any existing test that would catch it.
3. **Confirm cheap bugs**: when a test or command can show it in a minute, run it and mark the
   finding confirmed; otherwise mark it suspected.
4. **Concrete fix**: the code or the exact change, not "consider handling this".
5. **Severity, in proportion**:
   - **must-fix**: data loss, a security hole, a crash or wrong result on a normal path, or a
     missed requirement.
   - **high**: wrong result on a plausible edge path, or risky logic with no test.
   - **medium**: an unlikely edge case, or a maintainability problem that will cause bugs.
   - **low**: naming, style, smells.

For must-fix and high findings, a second pass (ideally a fresh subagent) tries to refute each one
against the code. Keep only what survives.

### 5. Report

```markdown
## Spec

- [must-fix] src/sync.js:30: the spec says "sync stops after 3 failed attempts"; the loop retries
  forever. Scenario: the server is down, so the client retries every second until it is killed.
  Fix: stop after the third failure and show the error.

## Standards

- [must-fix, confirmed] src/sync.js:42: a retry resends a batch the server already stored.
  Scenario: the first POST times out after the server saved it, so the batch is stored twice.
  Fix: send an idempotency key and have the server ignore repeats.
- [low] src/sync.js:10: `data2` does not say what it holds. Fix: rename it to `pendingBatch`.

Summary: 1 spec, 2 standards findings. Worst spec issue: endless retries. Worst standards
issue: duplicate batches on retry.
```

Zero findings is a valid result. Do not pad.

## Diagnose

### 1. Build a feedback loop first

This is most of the work. Before you read code for theories, get one command that shows the user's
exact symptom and can go red (broken) or green (fixed). Try, roughly in this order:

1. A failing test at a seam that reaches the bug.
2. A CLI run on a fixture input, diffed against the expected output.
3. An HTTP request script against a running server.
4. A headless browser script that asserts on the page, console, or network.
5. A replay of a captured request, payload, or log through the code path.
6. A minimal harness that calls the failing path with real inputs.
7. A property or fuzz loop for "sometimes wrong" bugs.
8. `git bisect run <check>` when a known-good version exists.
9. A differential run: the same input through the old and new version or config, then diff.

Make the loop **fast** (seconds), **sharp** (it asserts the symptom, not "did not crash"), and
**deterministic** (fix the time, seed randomness, isolate files and network). For a flaky bug, raise
the reproduction rate (loop it 100 times, run in parallel, add load) until it fails often enough
to study. If a person must click, script the steps as prompts the user answers, and print the
answers as `KEY=VALUE` lines you can read.

If you cannot build a loop, stop and say so. List what you tried and ask for access to an
environment that reproduces it, a redacted log or recording, or permission to add temporary
instrumentation. Do not guess at a cause without a loop.

Redact secrets in every command, log, and output you show (`<REDACTED>`); keep credentials in
environment variables.

### 2. Reproduce, then minimize

Confirm the loop shows the user's symptom, not a different failure nearby. Then remove inputs,
config, and steps one at a time, rerunning after each, until every remaining piece is needed.

### 3. Hypothesize

Write 3-5 ranked hypotheses before testing any. Each one must predict something: "If X is the
cause, then changing Y makes the bug disappear." A hypothesis without a prediction is a guess;
sharpen it or drop it. Show the list to the user if they are around; do not wait if they are not.

### 4. Probe one variable at a time

Prefer a debugger or REPL, then targeted logs at the boundaries that tell hypotheses apart. Never
log everything and grep. Tag temporary logs with one unique prefix (`[DEBUG-a4f2]`) so cleanup is
one search. For performance, measure a baseline first (timer, profiler, query plan), then bisect.

### 5. Fix the root cause

- The root cause is the **first** place the system did something wrong. Ask whether the state that
  triggered the symptom is legitimate. If yes, handle it where the code broke. If it should never
  exist, a check at the symptom only hides the bug: find what produced the state. Guards, retries,
  swallowed errors, and clamped values are the usual hiding places.
- **Fix the pattern**: search for the same fault elsewhere and fix those too.
- **Regression test first**, at a seam that reproduces the real pattern. Watch it fail, fix, watch
  it pass, then rerun the original loop. If no seam can reproduce it, say so: that is a design
  finding.
- **Two failed fixes that share an assumption?** Stop fixing. Write the shared assumption down as
  one sentence and test it directly before the next attempt.

### 6. Clean up and report

- The original loop passes, and so does the regression test (or the missing seam is written down).
- A search for the debug prefix finds nothing; throwaway harnesses are deleted.
- Report the root cause (which hypothesis held), the evidence, the fix, and one always-on signal
  (a log line, an assertion, a metric) that would have shown the cause at first look.
