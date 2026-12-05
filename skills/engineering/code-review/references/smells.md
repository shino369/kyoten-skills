# Code smells

A fallback checklist for the Standards axis when a repository has sparse written guidelines. Treat
every entry as a judgment call: prefix with "possible ..." and classify as `low` unless it leads to
a concrete defect. Written repository rules always take priority. Evaluate only the diff, not
untouched legacy code.

| Smell                  | Signal in a diff                                                   | Typical remedy                                          |
| ---------------------- | ------------------------------------------------------------------ | ------------------------------------------------------- |
| Vague identifier       | Name hides intent or contents (`tmp2`, `process`).                 | Pick a specific name; if none fits, revisit the design. |
| Copy-pasted logic      | Parallel code structure repeated across hunks or modules.          | Factor out one shared helper and reuse it.              |
| Feature envy           | Function reaches repeatedly into another object's internals.       | Relocate the logic beside the data it operates on.      |
| Parameter clump        | The same group of fields or arguments travels together everywhere. | Combine them into a single named structure.             |
| Primitive stand-in     | Raw strings or numbers represent domain concepts (IDs, currency).  | Wrap or type the concept explicitly.                    |
| Scattered branching    | Identical `switch` or `if/else` chains on the same tag reappear.   | Consolidate into a lookup map or polymorphic dispatch.  |
| Shotgun edits          | One conceptual change forces small tweaks across many files.       | Co-locate tightly coupled pieces in one module.         |
| Mixed responsibilities | Single file modified for several unrelated concerns.               | Partition so each module has one axis of change.        |
| Premature flexibility  | Flags, callbacks, or hooks unused by current requirements.         | Strip them out until an actual caller needs them.       |
| Deep call chain        | Callers drill through `a.b().c().d()` exposing internal structure. | Add a focused method on the outer object to hide depth. |
| Pass-through wrapper   | Helper or class that merely forwards calls unchanged.              | Invoke the underlying target directly.                  |
| Broken inheritance     | Subclass ignores or stubs out most inherited behavior.             | Replace inheritance with explicit composition.          |
| Distant mutable state  | Shared module/global variables mutated across multiple functions.  | Return values instead and narrow state to local scope.  |
