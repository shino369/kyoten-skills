---
name: design-principles
description: 'Design and test-first coding: shape types, data, and boundaries before code, give each piece of state one owner, subtract before adding, and write tests that check behavior. Use when designing or changing a module, API, data model, or architecture, planning a feature, refactor, or migration, or writing tests (TDD).'
---

# Design Principles

Get the shape right before the code, then build it in small slices that each prove themselves.
Scale the effort to the change: a one-line fix needs only "Smallest change" and "Done means"; a
new module or feature runs the whole workflow.

**The repository's own rules come first.** If AGENTS.md, CLAUDE.md, CONTRIBUTING.md, ADRs, or
rules files say how to design, test, or commit, follow them where they differ from this skill.

## Workflow

1. **Read before you shape.** Read every file the change touches, and their callers. Trace each
   system the data passes through. Write the requirement as one sentence.
2. **Redesign, don't bolt on.** Ask: "If this requirement had existed from the start, what would we
   have built?" Build toward that answer, even if you deliver it in steps.
3. **Sketch two shapes.** Before writing logic, write two different sketches (core types or data
   shapes, function signatures, module boundaries; 10-20 lines each). Pick the one where each
   piece of state has one owner, each task has one way to do it, callers need to know least, and
   invalid states cannot be written down. If the two sketches look the same, you did not look.
4. **Subtract first.** Remove the dead code, redundant checks, and duplicate paths the change
   touches, as its own commit, before you add anything.
5. **Build in vertical slices, test-first** (see Testing). One behavior per slice: failing test,
   smallest code that passes, green, commit.
6. **Converge on the end state.** When you replace an internal API, migrate every caller and delete
   the old API in the same change. Keep a compatibility layer only for outside users who depend on
   the old one. If a migration spans several commits, say where the build may break and run the
   full checks at the end.
7. **Prove it works** (see Done means).

## Principles

### Data and state

- **Data shape first.** Define the core types, list every read and write path, and pick
  structures that fit the most common path. The logic should then be obvious.
- **One owner per piece of state.** Derive values instead of syncing copies. A second flag that
  must agree with the first is a bug waiting to happen.
- **Model the domain in data.** Use a state machine instead of scattered booleans, a discriminated
  union or lookup table instead of `if` chains spread across files, a reducer instead of ad hoc
  mutation. Do not force it: keep plain code when the shape is local and stable, and distrust an
  abstraction that adds a layer without removing branches or invalid states.
- **Shared state between concurrent actors** (processes, tabs, async tasks, agents): ask what
  happens if another actor writes at the same time. If the answer is not "nothing", isolate it or
  give it a single writer (atomic rename, lock, queue).

### Boundaries and types

- **Validate at the boundary**: CLI arguments, config, environment variables, files, network
  responses, external APIs, database rows, and model output. Parse raw input into typed values
  once. Inside, trust the types: no repeated validation, no defensive null checks.
- **Pure core, thin shell.** Business logic lives in pure functions with no I/O and no framework
  imports. The CLI, handler, or hook only reads input, calls them, and writes output. Tests target
  the pure functions.
- **Let types reject bad states.** Give values that share a primitive but mean different things
  their own type (or a JSDoc typedef). Handle every variant of a union, with a default branch that
  fails. Derive types from the schema that owns the shape instead of writing a parallel one.
- **Fail loudly with a next step.** At the boundary, reject bad input with a message that says what
  to do. Do not swallow errors, retry blindly, or clamp values to hide a bad state.

### Size and readability

- **Smallest change that solves the problem.** Fewer lines beat elegant layers. Each decision
  lives in one place; pass its result, not the inputs to decide again.
- **No speculative generality.** No options, hooks, parameters, or validators that the requirement
  does not need. Design for observed use.
- **Keep reader load low.** Inline wrappers with one caller and layers that only forward. Prefer
  return values over mutation and locals over module state. Test: can a newcomer answer "where does
  X come from?" and "what can change X?" in 30 seconds?
- **Build the lever.** For a repetitive or many-place change (rename across files, migration,
  bulk check), write a small rerunnable script or codemod instead of editing by hand. Do the first
  case by hand, then prove the script reproduces it. Never build a framework for it.

## Testing

- **Loop per slice:** write one failing test for one behavior; run it and confirm it fails for the
  right reason; write the least code that passes; run it again. Do not write all the tests first.
- **Test at seams**: the public interface (exported function, CLI, HTTP endpoint, rendered UI).
  Before writing tests, write down which seams you will test and what each one catches.
- **Two imagined edits** decide whether a test is good. Break the behavior: the test must fail.
  Change the internals but keep the behavior: the test must pass.
- **Expected values come from the requirement** (a literal, a worked example, the spec), never from
  recomputing them the way the code does.
- **Mock only at system boundaries**: network, external services, the clock, randomness, slow or
  destructive I/O. Never mock your own modules. Pass boundary dependencies in as parameters.
- **Assert what callers branch on**: the error type or code, not the message wording. Pair "this
  never happens" with a test where it would.
- **No cheap seam?** Do not force a bad test (one that mostly tests mocks or needs production
  state). Use the closest rerunnable check (a script, a CLI run on a fixture, browser automation)
  and say so in your report, unless the repository requires a test.
- **Never weaken an assertion to make code pass.** Change a test only when the required behavior
  changed, and say why.

Examples of good and bad tests, and how to mock: [references/testing.md](references/testing.md).

## Done means

- **Check the real artifact**: run the feature, read the actual output or file, look at the diff.
  "It compiles", a file timestamp, or your own summary is not evidence. When a check surprises you,
  suspect the check before the system.
- **Report the evidence**: the command you ran and what it printed. For a bug fix, show the test
  failing before the fix and passing after.
- **Update what describes the behavior**: docs, examples, types, and comments change in the same
  commit as the code.
