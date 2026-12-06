# RoadBook: should it be rewritten?

An evaluation of RoadBook's design and implementation as of 2.22
(December 2026), to decide whether any part, or the whole, deserves a
rewrite. Nothing was changed for it. DayJournal has its own evaluation in
its `doc/REVIEW.md`; the parts that concern both apps are the same in both.

## Done since (3.0, rb3.app)

Francisco asked for the steps below, keeping two repositories, and they
are in RoadBook 3.0, installed as `rb3.app` next to the old `rb2.app`:
tests of the model, filters, statistics, AutoFeatures, the OCR and the
trade form (`tests/test_model.py`); the shared code in `util/`, the same
in both apps, with its README, rules and `util/check`; the OCR in a
process of its own; the trade form in `tradeform.py`; one line-based
protocol with DayJournal (`util/applink.py`); leftovers and dead code
removed (`cotasfvg.py`, unused methods; the chart widgets in `charts.py`);
hidden errors said on stderr. The rest of this document is the evaluation
as it was written.

## Verdict

No full rewrite. RoadBook is the smaller and the more regular of the two
apps: about 13,500 lines of Python in 34 modules, a data model described
once (`TABLES` in `data.py`, dataclasses mapped to CSV by their type hints
in `csv_mapper.py`) and one generic table widget (`objtbl.py`) used for
every list. That is a good design and it should stay.

What it lacks is not a new design but safety and sharing:

1. **Tests.** Two test files (about 300 lines), one of which needs data
   that is not in the repository. DayJournal has 38. Before any partial
   rewrite, RoadBook needs headless tests of its model and windows.
2. **The code shared with DayJournal**: about 4,900 lines kept as copies in
   both repositories, already drifting. Keep one copy.
3. **OCR in the window's thread.** Reading a dropped chart loads easyocr
   (torch) and runs it in the GUI thread, so the window freezes for
   seconds. DayJournal already solves this with a separate OCR process.
4. **The link with DayJournal**: command line flags and JSON over sockets,
   two ways for one conversation. Make it one protocol.

## What the program is now

A trading journal: trades with their setup, features, notes and charts,
grouped by year, month and week, with filters, a calendar, statistics and
plots, AutoFeatures (features found in the notes), OCR of dropped charts
to fill in a trade, a graphics window to draw on the charts (shared with
DayJournal), backups, and import of TradingView's trade lists.

The largest pieces:

| Module | Lines | What |
|--------|------:|------|
| `viewer.py` | 1,575 | the image view and drawing tools (shared) |
| `datawin.py` | 1,352 | the main window and the trade form |
| `drawing.py` | 1,336 | the shapes (shared) |
| `drawbar.py` | 1,239 | the drawing toolbar (shared) |
| `data.py` | 1,187 | the roadbook: tables, trades, instruments, load and save |
| `objtbl.py` | 1,096 | the generic table and its model |

## What works well and should stay

- **A roadbook is a folder of CSV files** (`trades.csv`, `setups.csv`,
  `features.csv`, ...) and the charts in `diarygraphs/`. Readable in any
  editor or spreadsheet, with a `file~` copy of the last version and
  atomic writes. Settings are now plain text in `~/lib/roadbook/settings`.
- **The model is described once.** Adding a table is one `Table(...)` line
  and a dataclass; `csv_mapper.py` does the rest from the type hints. Keep
  this pattern; it is the best idea in the program.
- **One table widget.** `ObjectTable` and `ObjectTableModel` edit any list
  of dataclasses, so every list behaves the same.
- **Names kept coherent.** Renaming a setup or feature updates the trades
  that use it.
- **The documents.** DESIGN.md maps the source and the storage; keep it
  current.

## What should change

### Tests first

With two test files, any larger change to `datawin.py` or `data.py` is a
risk. Add headless tests, as DayJournal has, for:

- loading and saving a roadbook (a small one kept in `tests/`, not in
  `/mnt/...`), including old files (renamed columns, missing prices);
- filters and the text filter's `!`, `|` and parentheses;
- statistics and AutoFeatures on known trades;
- the trade form: a dropped chart (with the OCR faked) fills it in.

`test_djdata.py` should carry its own small sample instead of reading a
path that only exists in one place. This is the step with the most value
and it makes the others safe.

### Two copies of the same code

| File | Lines | Lines that differ |
|------|------:|------------------:|
| `viewer.py` | 1,575 | 154 |
| `drawing.py` | 1,336 | 109 |
| `drawbar.py` | 1,239 | 14 |
| `winlayout.py` | 185 | 8 |
| `helpwin.py`, `tvops.py`, `upath.py`, `appconf.py` | 872 | 0 |

Almost a third of RoadBook is a copy of DayJournal's code. Every fix to
the drawing tools must be made twice, and the copies already differ.
Options, simplest first:

1. **One copy, checked**: a `common/` directory in each repository and a
   test that fails when it differs from the sibling clone.
2. **One repository for both apps**: `rb/`, `dj/` and `common/`, two specs,
   two release workflows. One copy and one history. Recommended: the apps
   are built with the same scripts, share code and talk to each other.
3. A pip package. More machinery than needed; not recommended.

### OCR out of the window

`datawin.ocr` calls `TradeOCR.OCR` directly, with a wait cursor: the first
time it loads easyocr and torch, and every chart blocks the window while
it is read. DayJournal's `ocrworker.py` runs OCR in a process of its own
and gets answers as JSON lines. Use the same worker (it would be one more
shared file) and keep `graphocr.py` for what it is good at, turning the
text read into trade fields. The trade form fills in when the answer
comes.

### DataWindow and TradeEdit

`datawin.py` has the main window (`DataWindow`, 804 lines) and the trade
form (`TradeEdit`, 404 lines) in one file. Not large by DayJournal's
standard, but the form deserves its own module (`tradeform.py`), with the
OCR and the chart drop, so the main window only lays out the tables, the
calendar and the statistics. Do it after the tests exist.

### The link with DayJournal

Today: `--operations`, `--import` and `--roadbook` flags when one app starts the
other, and JSON lines over the `RoadBook-ops` and `DayJournal-goto`
sockets when both run (`opswin.py`, `djlink.py`). Make it one protocol,
always over the socket (start the other app first when it is not running),
one line per request. Easier to test, and a person can try it by hand.

## What could change but need not

- **Leftovers.** `cotasfvg.py` is not used by the app (it imports
  pytesseract, which is not a dependency); move it out or delete it.
  `bar.py`, `pie.py`, `stackbar.py` and `plot.py` are small chart helpers
  that could become one `charts.py`.
- **`;` inside `;`-separated CSV cells.** Sets and lists are joined with
  `;`, the same character as the column separator, which works because
  every cell is quoted, but makes hand editing error prone. A different joiner
  (`|` or `,`) would be clearer; it needs a migration, so only if it bites.
- **Broad `except Exception`** keeps the window alive but hides errors;
  print them to stderr instead of ignoring them.

## What not to do

- **Not a rewrite in another language or toolkit**, nor a database or a web
  app: the CSV folder and PySide6 serve a personal portable app well.
- **Not merging RoadBook into DayJournal, yet.** Trades and statistics are a
  different job from captures and candles. Share the code first; merging
  the programs is cheaper to decide afterwards.

## Suggested order

| Step | Size | Gain |
|------|------|------|
| 1. Headless tests of the model, filters, stats and the trade form | a day or two | changes become safe |
| 2. One repository (or one checked `common/`) for the shared files | a day | fixes made once; the drift stops |
| 3. OCR in a separate process, shared with DayJournal | half a day | no frozen window when a chart is dropped |
| 4. The trade form in its own module | hours | a simpler main window |
| 5. One line-based protocol with DayJournal | a day | one way to talk |

Each step leaves the app working; none changes what the user sees, except
that dropping a chart no longer freezes the window.
