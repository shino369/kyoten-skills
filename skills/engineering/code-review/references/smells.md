# Code smells

A baseline for the Standards axis when the repository documents little. Each smell is a judgment
call: label it "possible …" and rate it low unless it causes a bug. A documented repository
standard always wins over this list. Match each smell against the diff, not the whole codebase.

| Smell                  | What it looks like in a diff                                               | Usual fix                                                |
| ---------------------- | -------------------------------------------------------------------------- | -------------------------------------------------------- |
| Unclear name           | A name that does not say what the thing does or holds (`data2`, `handle`). | Rename. If no honest name comes, the design is unclear.  |
| Duplicated logic       | The same shape of code in two hunks or files.                              | Extract it once and call it from both.                   |
| Feature envy           | A function that uses another object's data more than its own.              | Move the function next to that data.                     |
| Data clump             | The same few fields or parameters always travel together.                  | Bundle them into one type.                               |
| Primitive obsession    | A string or number standing in for a domain concept (ids, money, units).   | Give the concept its own small type.                     |
| Repeated switch        | The same `switch` or `if` chain on the same value in several places.       | One lookup table or one polymorphic call both share.     |
| Shotgun surgery        | One logical change needs edits scattered across many files.                | Gather what changes together into one module.            |
| Divergent change       | One file edited for several unrelated reasons.                             | Split it so each part changes for one reason.            |
| Speculative generality | Options, parameters, or hooks the spec does not need.                      | Delete them; add them when a real need appears.          |
| Message chain          | Callers walk `a.b().c().d()` through objects they should not know.         | Give the first object one method that does the walk.     |
| Middle man             | A function or class that only passes calls on.                             | Call the real target directly.                           |
| Refused bequest        | A subclass that ignores or overrides most of what it inherits.             | Use composition instead of inheritance.                  |
| Mutable state far away | Module-level or global state that several functions change.                | Return values instead; keep state in the smallest scope. |
