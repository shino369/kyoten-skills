---
name: design-principles
description: 'Architecture and test-first development: define data models, types, and module boundaries before implementing, keep a single source of truth per state item, trim complexity before adding code, and verify behavior through tests. Use when planning features, refactoring, migrating APIs, designing modules or schemas, or practicing TDD.'
---

# Design Principles

Settle the structure first, then deliver working increments that verify themselves one by one.
Match the depth of process to the size of the task: a trivial patch only needs "Keep changes
minimal" and "Definition of done", while a new subsystem or major feature uses the full sequence.

**Repository conventions take precedence.** Whenever `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`,
ADRs, or local rules specify design, testing, or commit practices, obey them over this guide.

## Process

1. **Inspect before designing.** Open every affected file along with its callers, and follow the
   data across every component it crosses. Summarize the goal in a single sentence.
2. **Design cleanly rather than patching onto legacy shape.** Consider what the architecture would
   look like if this requirement had been present on day one, then steer toward that design even
   when shipping incrementally.
3. **Compare two concrete options.** Draft two genuinely distinct outlines before coding (core
   types or schemas, key signatures, and module edges, ~10-20 lines each). Favor the design that
   assigns one owner to each state item, avoids parallel ways to achieve the same task, exposes
   less surface area to callers, and makes illegal states unrepresentable. When both drafts look
   nearly identical, push harder for a real alternative.
4. **Clean up before extending.** Strip dead paths, redundant guards, and duplicate logic in the
   area you are changing as a dedicated preliminary commit.
5. **Deliver in thin test-first slices** (see Testing). Implement one observable behavior at a
   time: red test, minimal passing code, green check, commit.
6. **Finish internal migrations completely.** When replacing an internal interface, update every
   caller and remove the legacy interface in the same effort. Retain shims only when external
   consumers depend on them. If a migration requires multiple commits, note any temporarily broken
   intermediate state and run the complete verification suite before finishing.
7. **Verify with real output** (see Definition of done).

## Core guidelines

### State and data modeling

- **Start with the data layout.** Specify the primary structures, map all read and write flows, and
  choose representations suited to the dominant access pattern so the surrounding logic stays
  straightforward.
- **Assign a single owner to every piece of state.** Compute derived fields on demand rather than
  synchronizing mirrors; duplicated flags that must stay aligned routinely drift out of sync.
- **Encode domain rules in structures.** Reach for explicit state machines over loose boolean
  sets, tagged unions or dispatch maps over repeated `if` ladders across modules, and pure
  transitions over scattered mutations. Stay pragmatic: plain local code wins when requirements
  are narrow and stable, and skip abstractions that add indirection without eliminating branches
  or impossible states.
- **Protect concurrent writers.** Whenever multiple processes, tabs, async jobs, or agents touch
  shared state, check what happens on simultaneous writes. Unless concurrent modification is
  harmless, isolate the state or serialize writes via an atomic rename, lock, or queue.

### Type safety and boundaries

- **Parse once at the edges.** Validate untrusted inputs where they enter (CLI flags, config files,
  environment variables, disk reads, HTTP payloads, third-party APIs, database records, and LLM
  output), converting them into typed internal representations. Trust those types inside the core
  instead of repeating defensive null checks everywhere.
- **Keep domain logic pure and shells thin.** Isolate computation in pure functions free of I/O
  and framework coupling. CLI entry points, HTTP handlers, and hooks should merely decode input,
  invoke the core, and emit output. Aim unit tests directly at the pure core.
- **Use types to block invalid combinations.** Distinguish primitives with different meanings via
  dedicated types or JSDoc typedefs. Handle every union member exhaustively with a failing
  fallback, and derive types directly from the authoritative schema instead of maintaining a
  second hand-written copy.
- **Reject errors clearly with recovery guidance.** At system edges, fail fast with an actionable
  error explaining how to recover. Never silently swallow exceptions, loop retries blindly, or
  clamp corrupt values to paper over broken state.

### Simplicity and maintainability

- **Keep changes minimal.** Concise, direct code beats elaborate layering. Make each decision in
  one location and forward the resulting value rather than passing raw inputs to re-evaluate later.
- **Avoid building for hypothetical futures.** Skip unused flags, extension hooks, extra
  parameters, or speculative checks; add flexibility only when concrete usage demands it.
- **Optimize for the reader.** Remove single-caller wrappers and pass-through layers. Favor
  returning new values over mutating arguments, and prefer local variables over module-level
  state. A newcomer should be able to trace where any value originates and what mutates it within
  half a minute.
- **Automate repetitive edits.** When renaming across many files, migrating patterns, or running
  bulk checks, write a small repeatable script rather than applying manual edits. Validate the
  transformation on one case by hand, confirm the script reproduces it, and avoid turning the
  script into a framework.

## Testing

- **Iterate one behavior at a time:** write a single failing test, verify it fails for the expected
  reason, implement the minimal code needed to pass, and rerun. Avoid writing an entire test file
  up front.
- **Target public seams:** test through exported functions, CLI commands, HTTP routes, or rendered
  views. Identify which seams you are exercising and which failure modes each covers before
  writing assertions.
- **Sanity-check tests with two mental mutations:** introducing a defect in behavior should break
  the test, while refactoring internal implementation details should leave it passing.
- **Derive expectations independently:** use concrete literals, hand-worked cases, or spec values
  rather than mirroring production logic inside the test.
- **Stub only external boundaries:** replace network calls, external APIs, clocks, RNGs, and slow
  or destructive I/O by injecting dependencies as parameters. Do not mock internal modules you own.
- **Assert on stable contracts:** check error classes or codes that callers handle rather than
  brittle prose phrasing. Whenever you assume a case cannot happen, add a test exercising that
  boundary.
- **When no clean seam exists:** skip contrived tests that mostly verify mocks or require live
  production state. Run the nearest reproducible check instead (fixture CLI invocation, script, or
  browser check) and document it clearly, unless repo policy mandates a unit test.
- **Do not dilute assertions to force a pass.** Modify an existing test only when the intended
  behavior actually changed, and state why.

Concrete examples of effective tests and boundary fakes live in
[references/testing.md](references/testing.md).

## Definition of done

- **Inspect the actual result:** execute the code path, inspect produced files or output, and read
  your diff. Compilation alone, file timestamps, or summaries are insufficient proof. If a check
  produces an unexpected outcome, verify the check itself before assuming the system is fine.
- **Include concrete proof:** cite the exact commands executed and their observed output. For bug
  fixes, record the failing test before the fix and the passing run afterward.
- **Sync accompanying artifacts:** update documentation, usage examples, type definitions, and
  comments in the same commit as the behavioral change.
