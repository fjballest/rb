# Coding rules (after Kernighan & Pike, The Practice of Programming)

These complement the Simplicity rules in CLAUDE.md and don't repeat
them. Follow the code already in the repo first: tabs, its naming,
its idioms. Simplicity, clarity and generality win over cleverness.

## Style
- Long, descriptive names for globals and module-level things; short
  names (i, n, p, t) for locals with a small scope.
- Functions are verbs (load_trades, draw_bar); predicates read as
  questions (is_open, has_stop). A name must say what the thing does,
  not what it used to do: rename when meaning changes.
- Write expressions the natural way: no double negatives, no nested
  conditional expressions, split long ones into named temporaries.
- Use the common idiom for a thing (for x in xs, with open(...),
  if/elif chains) and use it the same way everywhere.
- No magic numbers: name them as module constants, keep related ones
  together (often an Enum).
- Comment what a function or global is for, and anything surprising.
  Don't comment the obvious; if code needs a long comment to be
  understood, rewrite the code. A comment that disagrees with the code
  is a bug: fix both together.

## Interfaces
- Hide implementation details: a module exports a small, orthogonal
  set of functions; callers never touch its internals or globals.
- Don't act behind the caller's back: no hidden global state changes,
  no surprising side effects, no printing from library code.
- Whoever opens/creates a resource closes/frees it, in the same layer
  (use with).
- Detect errors low, handle them high: low-level code raises or
  returns a clear error; the UI/top level decides what to tell the
  user. Error messages name the program, the object and the cause.
- Exceptions are for exceptional situations, not control flow. Never
  swallow them silently (no bare except: pass).

## Design
- Start with the simplest data structure and algorithm that can work;
  choose the data structure first, the code usually follows from it.
- Build the smallest thing that does the job, then grow it. No
  speculative features, options or layers "for later".
- Look for an existing tool inside the code too: reuse or generalise
  a function in the repo or util/ before writing a near copy.
- Prefer data-driven code (tables, dicts of handlers) over long
  chains of special cases.
- Read the mouse and keys as acme does: idle until a press (or a mode
  picked from a menu) starts a gesture, written as one flow of code that
  gets every event of its window until it is done. No layers of filters
  each guessing at the same events with "held" flags; nothing redrawn
  under a gesture.

## Notation
- When a job repeats, write a tool: a little language, a table, a
  generator or a script, instead of more copies of hand-written code.
- Let the machine do the work: generate code, docs or tests from one
  source of truth rather than keeping copies in sync by hand.
- Use regular expressions and small specialised notations when they
  make the code shorter and clearer, not as a trick.

## Debugging
- Reproduce the bug first, ideally as a failing test; then fix it.
- Read the code and the traceback before changing anything; look at
  the most recent change first (git log/diff, bisect).
- Narrow down by divide and conquer: smaller input, fewer steps,
  print or log at the boundaries.
- Look for patterns in the failure (which values, how often, what
  numbers). Fix the cause, not the symptom, and check for the same
  mistake elsewhere.
- Debug it now; don't leave known bugs or "TODO: fix" behind.

## Testing
- Test at the boundaries: empty input, one element, limits, missing
  files, bad data, off-by-one.
- Check pre- and post-conditions; use assert for internal invariants
  that must hold, never for validating user input.
- Program defensively against bad input and always check results of
  calls that can fail.
- Test incrementally as code is written, simple parts first; know
  the expected output before running.
- Every bug fixed gets a regression test. Tests are automatic,
  self-contained (no real user data, settings or apps) and fast.
- Where possible, compare against an independent implementation or
  check conservation properties (totals before and after match).

## Performance
- Don't optimise what doesn't matter. First make it correct and
  clear; then measure (time, cProfile) before changing anything.
- Gains come from a better algorithm or data structure, not from
  tweaking statements. Fix the hot spot, measure again, stop.
- Cache or precompute only what is measured as expensive; don't
  store what can be cheaply recomputed.

## Portability
- Use the standard library and mainstream language features; avoid
  rare modules and version-specific tricks.
- Keep system dependencies (macOS, paths, Qt quirks) in one place
  behind a small interface, not scattered if sys.platform checks.
- Open text files with an explicit encoding (UTF-8); don't assume
  ASCII or English.
- Keep existing data and files readable: a format change keeps
  reading old files, or changes the name/version visibly.

## Documents
- Design documents link the files and identifiers they mention to the
  source, so B3 on them in apdf (macme) opens it there. A link target
  is an acme address relative to the PDF's directory, as in the repo:
  `../src/journal.py`, `../src/journal.py:/^def.parse[(]/` (prefer a
  regexp to a line number, which goes stale; `.` for a space, as apdf
  cuts a link at a space). No http: or absolute paths. md2pdf makes
  these links from the code spans by itself; other tools (pandoc,
  LaTeX, Typst) write them by hand. Check them with
  `mutool run $PLAN9/lib/apdflinks.js doc/DESIGN.pdf page`.
