# RoadBook design

This document is for people who want to read or change the source. For how
to use the program, see the [user manual](MANUAL.md).

RoadBook is a single-process desktop application written in Python with
PySide6 (Qt 6). There is no server and no database: a roadbook is a
directory of CSV files that is loaded into memory as Python dataclasses,
edited through Qt table models, and written back on save.

## Contents

1. [Running and building](#running-and-building)
2. [Source map](#source-map)
3. [Data model](#data-model)
4. [Storage](#storage)
5. [The main window](#the-main-window)
6. [Tables: ObjectTable and ObjectTableModel](#tables-objecttable-and-objecttablemodel)
7. [Keeping names coherent](#keeping-names-coherent)
8. [Trades, graphs and OCR](#trades-graphs-and-ocr)
9. [Calendar](#calendar)
10. [Graphics window](#graphics-window)
11. [Filters and statistics](#filters-and-statistics)
12. [Backups](#backups)
13. [Menus, toolbar and settings](#menus-toolbar-and-settings)
14. [The user guide](#the-user-guide)
15. [Tutorials](#tutorials)
16. [Conventions](#conventions)
17. [Where to make common changes](#where-to-make-common-changes)

## Running and building

It needs Python 3.12 or later (the releases are built with 3.14) and
macOS 14 or later on a Mac. Install its packages for your python3 (on the
author's Mac, MacPorts' python3 with the packages in ~/lib/python, set by
`PYTHONUSERBASE`; a virtual environment works as well):

```sh
python3 -m pip install --user -r requirements.txt
python3 rb.py                 # DEBUG=y prints OCR diagnostics
python3 -m PyInstaller --noconfirm rb.spec   # dist/rb3.app on macOS
```

`.github/workflows/python-app.yml` builds executables for Linux, Windows
and macOS with PyInstaller when run by hand on GitHub.

`version.py` holds the version that About shows; the release workflow
writes the tag it builds there. Fixes bump the third number (2.0.1), new
features the second (2.1).

`bin/releaseprj v2.7 notes.md` makes a release from master: it writes the
version to `version.py` and pushes it, runs the workflow and waits for it,
checks the three downloads and sets the release notes from `notes.md`,
adding the paragraph on what each download holds. `-n` only checks that the
release can be made, `-i` then installs it on macOS with `bin/mkprj`, and
`-s v2.6.1` removes the downloads of the release it fixes. `bin/mkprj` builds
the app and installs it in /Applications; `bin/syncprj` pulls and pushes, then
installs (`-r v2.7 notes.md` also releases). The scripts in `bin/` are copies of
the canonical ones in `~/bin`, the same in both repositories, and
`bin/README.md` describes them; they find what to build and release on
their own, and use only `gh api` for GitHub. A file `guide` at the top is
for personal notes and is ignored by git.

The screenshots of the README and the manual are taken again, after the
UI changes, by `QT_QPA_PLATFORM=offscreen python3 doc/mkshots.py [shot...]`
(`doc/mkshots.py`): it makes up a sample roadbook (`mksample`, with
`sample.make` of `sample.py`, as the tutorials' practice roadbook:
`sampletrades`, charts drawn by `chart`), opens each window on it and grabs it; `SHOTS`
names each one and what takes it. The capture of a trade imported is
DayJournal's, from its own `doc/mkshots.py`.

Tests run without a display and without easyocr:
`for t in tests/test_*.py; do QT_QPA_PLATFORM=offscreen python3 $t; done`
(each prints ALL OK). `test_model.py` checks a roadbook on disk (new,
saved, loaded again, an old one), names kept coherent, filters and the text
filter, statistics, AutoFeatures, the OCR of a chart from the text read and
the trade form with a chart dropped (a fake OCR process answers); it makes
its roadbooks, and sets `appconf.LIBDIR` so nothing of the user's is
touched. `test_ops.py` checks Import Operations and the socket, with a fake
DayJournal; `test_djdata.py` the prices from DayJournal's candles (it needs
a journal with data, `DJDIR`, else it skips); `test_util.py` that `util/`
is the same as in DayJournal; `test_grammars.py` that the documents show
the grammars of the code (`GRAMMAR`).

`bin/md2pdf` (a copy of the generic one in `~/bin`) makes the PDF of
each document in `doc`, next to it.

In the PDFs, a code span naming a file or a def, class or global of the
source links to it as an acme address relative to the PDF
(`../data.py:/^def.relto[(]/`, with `.` for each space, as apdf cuts a
link at a space): B3 on it in apdf opens the source there. A name
defined in several files needs its file named in the same paragraph or
table row, or written as `module.name` or `Class.name`.

## Source map

Files are grouped here by layer. Arrows in the import graph only go
downward: the data layer knows nothing about Qt widgets.

![The modules by layer](img/rb-modules.svg)

| Layer | File | What it holds |
|-------|------|---------------|
| Entry | `rb.py` | finds roadbooks on disk, creates `DataWindow`, opens the last roadbook used; `rb.py --ocr` is the OCR process |
| Main window | `datawin.py` | `DataWindow` (docks, wiring, open and save; Trade Features and Feature Setups shown with their tabs, `syncdocks`) |
| | `settingswin.py` | `SettingsDialog` (File ▸ Settings): `AccountEdit`, the trade types and the saved filters (`PairsEdit`) |
| | `tradeform.py` | `TradeEdit`, the trade form, with the charts dropped read by OCR in its process, and `FileDropLineEdit` |
| | `opswin.py` | `OpsWindow`, File ▸ Import Operations: the trades of a list, shown in DayJournal as they are gone to and imported with its captures (`djlink.capture`) |
| | `menus.py` | `MainMenus`: menu bar, toolbar, recent roadbooks and the button style of View ▸ Toolbar (in the `[settings]` of `~/lib/roadbook`, see `prefs.py`) |
| | `backup.py` | daily backups in `<roadbook>.dump/YYMMDD/`: `makebackup`, `cleanup`, `restore` and `BackupDialog` |
| | `icons.py` | inline SVG icons rendered to `QIcon` |
| Widgets | `objtbl.py` | `ObjectTable` and `ObjectTableModel`, a generic editable table over dataclasses, with grouping, find and replace, highlighting, and columns moved and hidden (`ColumnHeader`, kept by table name in the `[columns]` of `~/lib/roadbook`) |
| | `calwin.py` | `TradeCalendar`, `DayCalendar` and `YearView` |
| | `imgwin.py` | `ImageViewer`, the graphics window, and where drawings are saved |
| | `util/viewer.py`, `util/drawing.py`, `util/drawbar.py` | drawing on graphs: `ImageView`, the shapes and undo commands, `DrawBar` (shared with DayJournal), with `glyph` (the drawn icons) and `applystyle` (View ▸ Toolbar) |
| | `filterwin.py` | `FilterWindow`, `TextFilterEdit`, and the lists picking ✓/✗ values (`ChoiceButton`, `ChoicePopup`) |
| | `statswin.py` | `StatsWindow` (one page of statistics in groups, `GROUPS`; order, hidden ones and zoom in the `[stats]` of `~/lib/roadbook`) and `TodayPanel` |
| | `checklist.py` | `CheckBoxGroup`, a list of check boxes |
| | `find.py` | `FindReplaceDialog` |
| | `charts.py` | the chart widgets of the statistics, on Qt Charts |
| Logic | `query.py` | the filter language: `Query` (parse, match, `render`), `setkey`/`keystate` and `setdate`/`datestate` for the filter window, trade types and saved filters |
| | `stats.py` | `Filter`, `StatTotals`, `drawdowns`, `maxdrawdown`, `streaks`, the per-day/week/setup/feature/... aggregations and units |
| | `prefs.py` | RoadBook's `name = value` files in `~/lib/roadbook` (`load`, `save`, `get`, `put`) |
| | `util/tvops.py` | TradingView's lists of trades and histories of orders (the same file is in DayJournal): `read` (an `Op` of each entry and exit row, by the columns of `COLUMNS` in Spanish or English, or of the orders, `fromorders`, by `ORDERCOLUMNS`, with the stop and target), `kind`, `todict` and `fromdict`, `root` (the instrument of a symbol), `guesszone` (the time zone where the prices are in DayJournal's candles), `totrade` and `known`; `python3 util/tvops.py file.csv` lists them |
| | `graphocr.py` | `TradeOCR`: the trade data in the text read from a chart screenshot |
| Data | `data.py` | the dataclasses, `RoadBook`, the `TABLES` description, graph file naming |
| | `addedtrades.py` | the trades added and not yet known to be saved (`note`, `lost`, `putback`, `settle`, `drop`) |
| | `csv_mapper.py` | generic dataclass ↔ CSV mapping with atomic writes |
| | `newdata.py` | the CSV contents of a new roadbook |
| | `sample.py` | a made up roadbook: the tutorials' practice roadbook (`practice.py`, Help ▸ Tutorials) and the screenshots' sample |

`util/` holds the code shared with DayJournal: the same files in both
apps, which must stay the same (`util/README.md` has the rules;
`util/check`, run by `tests/test_util.py`, says when they differ). They are
imported as the package `util`: `appconf.py` (settings in `~/lib`),
`upath.py` (paths shown), `applink.py` (the apps talking), `ocr.py` and
`ocrworker.py` (OCR in a process of its own), `viewer.py`, `drawing.py`,
`drawbar.py` (drawing), `winlayout.py`, `helpwin.py`, `tutor.py` (Help ▸
Tutorials), `tvops.py` and
`busy.py` (the busy cursor: `busy()` around work that holds the app,
`Busy` for work in the background, as the OCR of the charts; the only
code that sets the cursor).

## Data model

All in `data.py`. Each table row is a `@dataclass`; the field order is the
CSV column order.

![The data model: the roadbook's lists and how their rows refer to each other by name](img/rb-model.svg)

| Class | Key field | Notes |
|-------|-----------|-------|
| `Account` | (one row) | account size, `neutral` threshold, `fixed`, `copygraphs`, format `version` |
| `Currency` | `name` | `euros2`: the rate of the `forex` pair (quote units per base unit: dollars per euro for EUR/USD; through the other currency for a cross like GBPSEK; the value in euros with no pair), used to convert results (see `toeuros`) |
| `Instrument` | `instrument` | `aka`: a list of expressions for other names (`MNQ*`, `*nasdaq*`, see `akapattern`; `DEFAULTAKA` for NASDAQ, DAX and SP500 when empty), `currency`, `pipmoney` (money per point), `scale` (to normalize points), and other per-instrument numbers |
| `Setup` | `setup` | name and description |
| `Feature` | `feature` | `setups`: the setups it applies to, empty means all; `aka`: a list of other names (the `AKA` column, optional in the CSV) |
| `Trade` | `trade` (number) | instrument, setup, date and times, `dir`, `lots`, `tp`, `stop`, `out` (points), `euros`, `graf` (list of graph paths, primary first; full paths in memory, written relative to the roadbook directory when inside it, see `relto`/`absto` in `data.py`), `notes`, `has` (set of feature names) |
| `Trade1` | | the version 1 trade format, converted with `Trade.old2new` on load |

Trades reach the roadbook through `t.rb` (set after loading), which they use
to find their instrument and currency:

- `Trade.points()` is `out`; `Trade.ptseuros()` is `euros` when set, else the
  points times lots, money per point and currency rate.
- `Trade.result(neutral)` returns `Result.OK`, `KO` or `Neutral` by comparing
  euros (or points) with the account's `neutral` value. The same rule colours
  rows, groups and calendar days.
- `Trade.checkOut()` validates a trade and returns an error text or `None`.

`RoadBook` holds the lists (`trades`, `setups`, `features`, `instruments`,
`currencies`), the `account`, `dir`, `dirty`, the filter of the trades
(`listfilter`, a function of the trades, or `None`) and the next trade
number. Trades come in only through `addtrade(t)` (numbered with `nextId`
when it has no number, given its defaults, dirty) and go out only through
`deltrade(t)`: the trades table, Import Operations, the trades sent by
DayJournal and those put back after a crash all use them. It also has the
lookups (`findInstrument`, `setupNames`, `featureNames(setup)`...), the
"is this name used" checks for deletes, and the rename and defaults helpers
described below. `setfilter(fn)` keeps which trades `fn` lists (`listed`,
their ids) and `listedtrades()` is those of `trades`, in its order, plus
those added since (`addtrade` lists them); a trade edited stays listed or
not until the filter is set again, so none vanishes under the mouse. With
no filter it is `trades` itself. Nothing keeps a filtered copy of the
trades, so no change can go to a copy and miss the roadbook (the bug of
4.3);
`clearfeatures` and `autofeatures` (the Features tab's ClearAll and
AutoFeatures buttons) work on it, the latter matching feature names and aka
names in the notes with one case-insensitive whole-word regex per feature
(`namepattern`: optional lowercase final `s`, `*` wildcards in aka names).
`featurepatterns` builds those regexes and `featuresin(notes, setup)`
returns the feature names found in some notes; the trade form's
AutoFeatures button uses the latter on the form's notes and setup.

## Storage

Roadbooks are looked for (`rb.locaterbs`) in `$RBDIR`, or else in
`data.tradedirs()`: `/u/trade`, or `~/u/trade`, and when there is no `u`
directory (`UDIRS`), `trade` in the system's documents directory
(`QStandardPaths`) and the documents directory itself; then in the home and
documents directories. `tradedir()` is where New, Open and Save As start.

![A roadbook on disk, and how it is loaded and saved](img/rb-storage.svg)

A roadbook is a directory:

```
account.csv  trades.csv  setups.csv  features.csv  activos.csv  divisas.csv
diarygraphs/trade12dax.png  diarygraphs/trade12dax.1.png  ...
diarygraphs/trade12dax.drw  (the drawings on trade12dax.png, if any)
```

`TABLES` in `data.py` describes each list-like CSV once: the `RoadBook`
attribute, the file name, the dataclass, the sort key applied when loading, and
column renames (trades store `datein` as `date` and `has` as `with`).
`RoadBook.load()` and `save()` loop over it, so adding a table means adding
one `Table(...)` line plus its dataclass.

`csv_mapper.py` maps dataclasses to CSV by their type hints:

- `;` is the column separator, and `set[str]` and `list[str]` cells are
  `;`-joined too. Sets are sorted when written; lists keep their order.
- `date`, `time`, `Enum`, `bool`, numbers and `Optional[...]` are supported.
  An empty cell for a field with a default takes the default.
- `load_objects_from_csv` returns `(objects, errors)` and does not stop at a
  bad row.
- `write_objects_to_csv` writes `file.tmp`, flushes and `fsync`s it, then
  `os.replace`s it over the target, so a crash never leaves half a file.
  Before that, `RoadBook.savetable` copies the old file to `file~`.

The optional trade prices (`pricein`, `pricestop`, `pricetp`, `priceout`)
are the last fields of `Trade`, so they are the last columns, and a file
without them loads with them empty. `djdata.py` reads the candles of the
DayJournal folder (`folder`, setting `dayjournaldir`; files named
`MNQ-260311.m1.csv.gz`, UTC seconds, the lowest time frame there is) and
`inferprices` sets the prices of trades with `infer`, a copy of DayJournal's
`link.infer`: keep the two the same. `tests/test_djdata.py` checks it with a
DayJournal folder (`DJDIR`).

When quitting, `DataWindow.closeEvent` quits the app on a timer, and
`rb.py` ends with `os._exit` after `exec`, writing the settings first:
quitting from inside the close event while macOS terminated the app ran
PySide's teardown twice and crashed.

`addedtrades.py` keeps `added.txt` in the roadbook's folder, there only
while some trade is in it: a copy of each trade accepted in the form (or
imported), written apart from the roadbook in memory, with the captures
dropped on it and the names they take (`captures`, `renamed`): it is written
before renaming them, and `whereis` finds them under either name.
`DataWindow.offerlost` asks about those the roadbook lacks
(before saving, on leaving it in `mayleave`, and after loading one), and
`settle` loads the roadbook from the disk again after a save: only then do
the captures go to the Trash and the trades leave the list.

Format migration happens in `RoadBook.loadtable`: when `account.csv` has a
`version` older than `VERSION`, the trades are read as `Trade1` and
converted with `Trade.old2new`; saving then writes the new version. `canonlist` repairs graph
lists that older versions saved sorted by name.

`RoadBook.mknew(dir)` writes the template files from `newdata.py`
(`newdata.py` has CRLF line endings; keep them).

### Importing operations

`tvops.read` pairs the entry and exit rows of each trade number of a
TradingView CSV into `Op`s, with their times naive as the file has them;
`totrade(op, rb, setup, zone)` makes a `Trade` of one, its times moved from
`zone` to local ones (`tolocal`), its `out`, `tp` or `stop` as `TradeEdit`
makes them from entry and exit prices, its prices and `euros` (the net
P&L). `OpsWindow` keeps the ops and checks; going to a row calls
`djlink.goto(t, inst, multitf=True)`. Import Checked numbers each trade
with `nextId`, asks DayJournal for its capture with `djlink.capture`
(`request(..., multitf=True, capture=path)` sent with `ask`, which waits
for DayJournal's answer: it saves its multi-TF view at the path and
answers `ok` once it is saved), and adds it through `defaultsfortrade`,
`storegraphs` (the PNG copied to `diarygraphs/`) and `opswin.add`
(`rb.addtrade`, then the table listed again); `refreshnames` and `dirtiedTrades` follow. The first
capture that fails stops the import.

`tvops.ispositions` tells a list of trades or a history of orders by its
header (`kind`). `DataWindow`
accepts one dropped (`dragEnterEvent`, `dropEvent`), and the trades table
sends the files dropped on it through `droppedops` (`opswin.dropped`)
first. `opswin.serve`, started by `rb.py`, answers DayJournal's requests
on the local socket `rb3` (`util/applink.py`: one line per request, a verb
and a JSON object, and one line back). DayJournal's Import
Operations: `known {"items": [ops]}` is answered with the trade each one is
(`knownof`) and the roadbook open, `open {"roadbook": dir}` opens that
roadbook (`openroadbook`), and `import {"items": [ops with "graph"], "setup"}` with what
`importops` did (`added`, `known`, `saved`: it saves when the roadbook had
nothing else unsaved); the ops are `tvops.todict`s, their times local.
Each item can bring its own `setup` and `notes` (the notes end with `(TV#n)`), and the request a `roadbook`: when it is
not the one open, `importops` answers an error and adds nothing.
When RoadBook is not running DayJournal starts it, asks it to `open` the
roadbook picked and then sends the trades: nothing goes on its command
line. `tests/test_ops.py` checks the parsing, the window,
drops and the socket, with a fake DayJournal in another process.

## The main window

`DataWindow` (`datawin.py`) is a `QMainWindow` with no central widget; all
content is in dock widgets:

- Left, tabbed: Trades, Calendar, Setups, Features, Instruments, Currencies,
  Account (`self.leftdocks`).
- Right, tabbed: Trade Features, Feature Setups, Today (`self.rightdocks`).
  `shrinkrightdock()` gives them their minimum width at start.

![The main window: its docks, the windows it opens and the signals between them](img/rb-window.svg)

`changedata(rb)` installs a roadbook: it hands each list to its table,
refreshes the panels and calendar, opens the latest trade groups
(`initialgroups`) and records the roadbook as recent.

Components talk through **Qt signals**, never callbacks passed in
constructors. The main ones:

| Signal | From | Handled by |
|--------|------|------------|
| `selected(obj)` | each `ObjectTable` | `selectedtrade` / `selectedfeature`: right panels, calendar, graphics |
| `dirtied()` | tables, check box groups | `DataWindow.dirtied`: marks the roadbook maybe unsaved (`RoadBook.dirty` then compares `snapshot()` with the one taken on load and save; `changes()` lists the differences) |
| `edited()`, `removed(obj)` | tables (rows added or deleted) | `dirtiedTrades`, `refreshfilter` |
| `renamed(old, new)` | name tables | `renamedSetup`, `renamedFeature`... |
| `fieldChanged(obj, name)` | tables | `tradeFieldChanged`, `nameFieldChanged` |
| `graphicsRequested(obj)` | trades table | `tradegraphics` |
| `filterChanged(flt)` | `FilterWindow` | `setfilter` |
| `moved(delta)`, `jumped(last)` | `ImageViewer` | trades table `next`/`prev`/`edge` |
| `tradeSelected`, `tradeActivated`, `monthChanged` | `TradeCalendar` | `calendartrade`, `calendaropen`, `calendarmonth` |
| `changed()` | `TradeEdit` | `dirtiedTrades` |

`dirtiedTrades()` is the "trades changed" hub: it marks the roadbook dirty
and refreshes the Today panel, the totals label, the calendar and the stats
window.

## Tables: ObjectTable and ObjectTableModel

`objtbl.py` is the most reused piece. `ObjectTableModel` is a
`QAbstractTableModel` over a list of dataclass objects; the columns are the
dataclass fields (in an optional `order`), shown and edited as text through
`csv_mapper.format_value` and `convert_value`. `ObjectTable` is the widget:
the view, the buttons (New, Del, Edit, Find, plus optional Graphics, Filter,
Stats), the info label and the find dialog.

Options passed by `DataWindow`:

- `rdonly`: columns that can't be edited.
- `uniquekey`: column 0 is a unique, non-empty name; changing it emits
  `renamed(old, new)` *before* the value changes, so the roadbook can still
  find things by the old name.
- `editor(obj, filepath)`: a dialog used to create and edit rows (the trade
  form) instead of in-place creation.
- `canremove(obj)`: vetoes deletes.
- `groupby`, `sortkey`, `groupinfo`: turn on grouping (used for trades).

### Grouping

With `groupby` set, the model keeps two extra lists:

![The lists of a grouped ObjectTableModel](img/rb-objtbl.svg)

- `order`: all objects sorted by `sortkey`.
- `rows`: what the view shows, a mix of `Group` header rows and objects.
  Objects inside a collapsed group are left out.

`groupby(obj)` returns the object's groups from the outside in, as
`(key, label)` pairs with keys unique across levels; for trades that is
`(year,)`, `(year, month)`, `(year, month, isoweek)`. `collapsed` is a set of
group keys, and `build()` recomputes `rows` from `objects` and `collapsed`.

Rules to keep in mind when touching the model:

- **Never index `objects` by view row.** Use `objat(row)` (an object or
  `None` for a header), `entry(row)`, `rowof(obj)`, `isgroup(row)`.
- Structural changes (`insertRows`, `removeRows`, `toggle`, `collapseexcept`,
  `changedata`) rebuild through `regroup()`, which is a model reset.
- The trades table doesn't own its rows: `changedata(rb.trades,
  rb.listedtrades, rb.addtrade, rb.deltrade)` gives it the list, how to
  list its rows, and how to add and delete one. `insertRows` and
  `removeRows` call those and list the rows again (`relist`); the other
  tables add to and delete from their lists themselves.
  `ObjectTable` saves the current object and scroll position in
  `modelAboutToBeReset` and restores them, plus the header spans and the
  corner triangle, in `modelReset`.
- `reveal(obj)` expands the groups holding `obj` and returns its row; use it
  before selecting an object that may be hidden (`ObjectTable.selectobj`).
- Navigation (`next`, `prev`, `edge`) and find walk `ordered()`, so they
  reach trades inside collapsed groups.
- Editing a value that changes an object's place (date or sort key) defers a
  `regroup()` with `QTimer.singleShot(0, ...)`, so the reset does not happen
  under the editor that is committing the value.

Without `groupby`, `rows` and `order` are `None` and the model is a plain
list, which is what the setups, features, instruments and currencies tables
use.

### Find, replace and highlighting

`ObjectTableModel.find(index, pattern, backward)` searches cell text object by
object, wrapping around. `replace` goes through `setData`, so replacing runs
the same validation and signals as typing. `replaceall` uses `setvalue`
directly and reports how many cells changed and how many were refused.
`HighlightDelegate` paints the matches of the current pattern in yellow and
the current cell in orange.

Each table's Ctrl+F shortcut only works while that table has the focus;
`MainMenus` turns them off and gives Ctrl+F to **Edit ▸ Find**, which picks
the table that is shown (`DataWindow.findintable`). Several window-wide
shortcuts for the same key would cancel each other in Qt.

## Keeping names coherent

Trades refer to setups, features and instruments by name, features refer to
setups, and instruments refer to currencies. Two mechanisms keep those
references valid:

- **Renames.** A name table emits `renamed(old, new)`, and `DataWindow`
  calls `RoadBook.rensetup`, `renfeature`, `reninstrument` or `rencurrency`,
  which rewrite every reference.
- **New names.** When a trade field (`instrument`, `setup`, `has`) or a
  feature's `setups` or an instrument's `currency` is set to a name the
  roadbook doesn't have, `tradeFieldChanged` / `nameFieldChanged` call the
  `default*` helpers (`defaultinstr`, `defaultsetup`, `defaultfeatures`...),
  which add a default entry, and `refreshnames()` shows it.

Deletes of names in use are vetoed by `canremove` with the `*Used` checks.

## Trades, graphs and OCR

`TradeEdit` is the trade form. It turns its fields into a `Trade` in
`edited()`, validates it with `checkOut()`, copies it into the existing trade
(`copy_from`) when editing, stores new graphs and fills in missing names with
`defaultsfortrade`.

Graphs:

- `RoadBook.mkgraphpath(t, k)` names them `diarygraphs/trade<N><instr>.png`
  (k = 0, the primary graph) and `trade<N><instr>.<k>.png`; `graphindex` reads
  k back.
- `RoadBook.storegraphs(t)` copies the graphs of a trade that are not yet in
  `diarygraphs/` to the first free name, keeping their order and never
  overwriting a file. Graphs already there are left alone.
- `graphpaths(t)` returns the paths to show, and `findgraphs` / `savegraphs`
  handle Save As.

OCR: the charts dropped on a trade with no graphs are read in a process
of its own (`TradeEdit.readcharts` with `util/ocrworker.py`, which starts
`rb.py --ocr`, or the app with `--ocr`, running `util/ocr.serve`), so the
form keeps working while easyocr loads and reads; the form says "Reading
the charts…". When they are read (`chartsread`), `graphocr.py` takes the
text and its boxes: `TradeOCR.OCR(path, setups, instrs, results)` extracts
the instrument, setup, direction, TP and stop points, success, size, date
and times. `TradeEdit.ocrbest` scores each chart (`ocrscore`: a known
instrument counts most), makes the best the primary graph and fills in what
is still empty (`pnginfo`; its setup brings that setup's features). A new
trade starts with no instrument or setup, for the charts to fill in.
A new trade (`TradeEdit.isnew`) shows the primary capture at the right of
the form (`CaptureView`, an `ImageView` with no drawing tools), as large as
the form, to check what was misread; `showcapture` starts it on the trade,
An image DayJournal saved has its facts in a PNG text (`graphocr.djfacts`,
key `FACTSKEY`, written by DayJournal's `capture.withfacts`): `OCR` then
takes the trade from them (`TradeOCR.fromfacts`) without reading the
pixels; else `titledate` gives the day in DayJournal's title when the
time axis has none. `tests/test_djcaptures.py` checks both, the OCR side
on what DayJournal's `tests/test_owncaptures.py` read in its own charts.
`graphocr.tradearea`: the green and red labels of the position down to the
colored entry and exit marks of the time axis under them (`TradeOCR.area`).
`python3 graphocr.py chart.png` reads one here and prints its data.

- Instrument: `instrumentin` matches each text against the roadbook's
  `instrumentpatterns` (each name and its aka expressions; `DEFAULTAKA`
  without a roadbook), the longest match winning in a text (so NASDAX is the
  Nasdaq, not the DAX); the instrument named most wins. `findInstrument`
  falls back to the aka expressions and `instrumentname` turns a name into
  the instrument's, for trades loaded or edited and for the OCR.
- Direction: the middles of the *Stop:*, *Objetivo:* and *Cerrado/Abierto
  PyG* labels go to `_side`; a stop below the target or the entry is long.
- Times: `timelabels` pairs each `yy-mm-dd` date text with its time (in the
  same text or the box just right of it, with `:` read as `*`, `.`, `;`...)
  and `labelcolor` takes the median color of the label (green entry, red
  exit). `_times` takes the latest green and red ones and converts them
  with `chartzone` (the *UTC±h* text, or New York for the Nasdaq) and
  `tolocal`; it sets the date too. Without date labels it falls back to
  `_dates`, the old text-only search. All of it uses one EasyOCR pass.

## Calendar

`calwin.py`:

- `DayCalendar` is a `QCalendarWidget` that paints its own cells
  (`paintCell`) from a `date → colour` map, so day colours are not hidden by
  the selection. The selected day gets a frame instead. With `onemonth=True`
  it shows a single month and no navigation (used by the year view).
- `YearView` holds twelve `DayCalendar`s in a scroll area and reflows them to
  the available width.
- `TradeCalendar` combines a month and a year view. `settrades(trades,
  neutral)` groups the trades per day and colours each day by its total.
  It emits `tradeSelected` and `tradeActivated` with the first trade of a
  clicked day, and `monthChanged` when *the user* moves to another month.
  `showdate()` moves it when a trade is selected elsewhere, with `quiet` set
  so that does not emit `monthChanged`.

`tradeorder` (date, time, number) is the trade sort key shared by the
calendar and the trades table.

## Graphics window

`ImageViewer` (`imgwin.py`) shows one graph of a list at a time in an
`ImageView` (`viewer.py`), a `QGraphicsView` that holds the graph and its
drawings, in graph coordinates. `ImageView.mode` is `"fit"`, `"real"` or
`"zoom"` and is kept across graphs and trades. Double clicks, and a two finger
double tap on a trackpad (`viewportEvent`), cycle through
`dstep` (zoom ×2, ×2 again, fit), keeping the clicked point under the mouse.
The view sends the arrow, Home and End keys as `navigate` (its `navkeys` are
set by `imgwin.NAVKEYS`), unless a text box is being edited; the buttons
don't take the focus, so the keys stay with the view. The window never
selects trades itself: it emits `moved(delta)` and `jumped(last)`, and the
main window selects the trade, which in turn calls `setimage()` back.
**Dup** (`ImageViewer.dup`) opens a clone (`clone=True`) with the same
graphs, graph and unsaved drawings; it is titled *View* instead of *Trade*,
its Prev and Next are disabled and its `navigate` only takes "less" and
"more", so it never emits `moved` or `jumped`. The clones open are in
`imgwin.views`, and `DataWindow.closeEvent` asks about their drawings too.
**Journal** (`ImageViewer.dayjournal`, with `djlink.py`) sends the trade
shown (`trade` and `rb`, set by `DataWindow.tradegraphics`) to DayJournal
in a `goto` request on DayJournal's socket `dayjournal3` (`util/applink.py`): its instrument and
the names it goes by, its entry and exit as seconds since 1970 (from the
local times of the trade), its direction and number, and its points out, to the stop and to the target (`out`, `stop`, `tp`), for DayJournal to find its prices, or its prices when it has them (`price`, `sl`, `tpprice`, `exitprice`). With no DayJournal
listening it starts one (`open -a dayjournal3` on macOS, `dayjournal3` on
the path elsewhere) and sends it once it listens.

`util/winlayout.py` (shared with DayJournal) makes the Window menu (`windowmenu`). `windows()` are the visible
top level windows of kind Window or Dialog (not tool windows, so not the
floating draw bar or docks), sorted by their place on the screen with the
active one first. The layouts in `ALL` take the screen rectangle and the
number of windows and return a rectangle for each (`grid`, `split`,
`mainleft`, `maintop`, `cascade`); those in `ONE` place the active window
alone. `place` sets a window's frame on its rectangle and moves it back on
the screen when its minimum size is larger. `narrow` lets the push buttons of the tables and the graphics window
shrink to their text, so the windows fit those rectangles.
The Window menu is in `MainMenus.mkmenubar`, and in the graphics windows
only on macOS, where the menu bar is the screen's.

Drawing is the same code as in DayJournal (pyjou); keep `viewer.py`,
`drawing.py` and `drawbar.py` the same in both:

- `drawing.py` has the shapes (`LineShape` for lines and arrows,
  `PencilShape`, `CircleShape`, `RectShape`, `ImageShape` (a picture pasted, kept as its PNG), `TextShape`, `FibShape`), the fib level sets (`FIBSETS`), their JSON form (`todict`,
  `fromdict`) and the undo commands (`AddCmd`, `DeleteCmd`, `MoveCmd`,
  `GeomCmd`, `TextCmd`, `StyleCmd`), run by `History`, the undo of each
  image for as long as the app runs (showing another one and back keeps
  it). Lines, ellipses, rectangles and fibs
  have handles (`handles`, `movehandle`, `geom`, `setgeom`): the view draws
  them on the ones selected and dragging one reshapes it. A line with
  `extend` is drawn across the image (`drawn`), keeping its two points; a
  label aligned left or right goes at that end (`endlabelrect`). The view
  copies the drawings selected to the clipboard (`DRAWMIME`) and pastes
  them under the mouse (`copydrawings`, `pastedrawings`).
- `ImageView` turns the mouse into shapes for the tool chosen (`settool`),
  keeps them inside the graph, snaps lines to horizontal or vertical with
  shift, and pushes each change on its `QUndoStack`, which is cleared when
  another graph is shown. It emits `drawchanged` on every change.
- The crosshair: `ImageView.cross` is the scene point under the mouse
  (`crossat`: None when off, out of the image, while drawing, with a button
  down or while a text is edited), set on mouse moves, scrolls and zooms;
  `drawForeground` draws the two lines across `sceneRect` with a cosmetic
  white pen in difference mode, so they show on any chart, and `setcross`
  repaints only the strips they cover. `DrawBar` keeps it always on, and
  its **Hide** button (H) hides all the drawings (`togglehidden`,
  `setdrawingsshown`), becoming Show. A double click on a fib opens its
  levels (`editfib`, with the `fibform` of `DrawBar`), showing them on
  the fib while the form is open (`FibDialog.changed`, `shown`) and
  putting it back before the one `LevelsCmd`; `pickcolor` shows colors
  the same way as they move in the `QColorDialog`.
- `ImageView.renderimage` renders the scene (image and drawings, without the
  selection) at the image's size; `copyimage`, `DrawBar`'s **Copy**
  (⇧⌘C), puts it on the clipboard.
- `drawbar.DrawBar` is the toolbar: tools, color, width, undo, redo, delete,
  and the menu of fib levels (OTE, Quadrants, PO3, Custom; the custom ones
  are kept in `~/lib/drawing` (`appconf.drawsettings`), shared with DayJournal).
- The mouse works in gestures (`util/gesture.py`, shared with DayJournal,
  as acme reads its mouse): a press on the image (or picking, Scale and
  Crop Panel) starts one, a generator that gets every mouse event and key
  of its window until it is done (`ImageView.starters`: `drawgesture`,
  `copygesture`, `shiftgesture`, `reshapegesture`, `selectgesture`).
- A fib is drawn in steps (`ImageView.drawfib`, `drawstep`): the two points, by dragging
  or clicking, then a click for the right end of the lines, or a double
  click on the second point to take them to the right edge; the right
  button or Esc drops it. The custom form (`FibDialog`) has 20 rows
  (check, level) and the diagonal box; it is kept as JSON under
  `customfibrows`.
- Sets saved by name: the custom fib levels (`FibDialog`'s Name, `savefib`,
  `savedfibs`) and the look of rectangles, lines, arrows and circles (the
  Save as field `namerow` adds to `RectDialog` and `ShapeDialog`; the view
  emits `shapesaved(kind, name, preset)` and `DrawBar.shapesaved` keeps the
  `SHAPEKEYS` of it with `saveshape`), as JSON under `savedfibs`,
  `savedrects`, `savedlines`, `savedarrows` and `savedcircles` in
  `~/lib/drawing` (`appconf.drawsettings`). `mkfibmenu` and `mkshapemenu(kind)`
  rebuild the menus after them; picking one calls `ImageView.setpreset(kind,
  preset)` (`presets`, used when the next shape of that kind is made, and
  applied to the ones selected). `SavedDialog` (Edit Saved…) edits
  (`DrawBar.editpreset`: the `FibDialog`, or the shape's form on a
  stand-in shape, with no name row), renames and removes them (saved
  ones are kept sorted by `viewer.namekey`; the name rows are `NameBox`es);
  a name in the menu, given in a form or a rename, replaces that one if
  the user says so (`askreplace`; a built-in one is replaced as edited,
  `keepfib`, `shapesaved`), and only Plain and Custom can't be used. The
  one in use is drawn as edited. The
  built-in sets are listed first and can be edited as well: what changed
  of them is kept apart (`edited`, `setedited`: `editedfibs`,
  `editedrects`) and `builtinsets` lays it over `FIBSETS` and `RECTSETS`;
  Remove drops the change. A fib set may keep `width`, `dash` and `color`
  (`fibpreset`, `fibstyle`), which `ImageView.fibstyle` uses for the next
  fibs and `applyfib` gives the ones selected.
  Edit Looks (`DrawBar.looksact`, in the window's Edit menu) opens
  `LooksDialog`: a tree of `LOOKKINDS` and their looks (`looknames`),
  checkable with tristate parents, and the `LOOKFIELDS` rows, a check and a
  value each; `DrawBar.applylooks` gives each look checked the changes its
  kind keeps (`changedlook`, `lookkeys`), saved or `edited`, and with
  the drawings box calls `relookdrawings` with only the fields checked,
  for the drawings made with each look (`lookmark`: its label, a fib's
  levels, else all of it) or, for a kind checked whole (`kinds`), for
  every drawing of it (an empty look matches all). Apply and OK emit
  `applied`.
  The context menu of a drawing (`ImageView.contextMenuEvent`) is filled by
  `DrawBar.presetmenu`, set as `view.presetmenu`: the fib sets or the looks
  of its kind, applied by `applyfib` or `applypreset` to it and the others
  of its kind selected, without changing what the bar draws next. A fib's
  `from2` (the **From 2** box) starts its lines at `p2` (`FibShape.start`);
  it goes with its levels and diagonal everywhere (`LevelsCmd`, the custom
  rows, the sets saved). The form of a fib drawn (`fibform`'s `style`)
  also asks for its look (`FibShape.LOOK`: width, dash, color, label size
  and `labelat`, left or right), a `PropsCmd` in the same undo step, and
  for a fib drawn its `extend` (a `GeomCmd`);
  `RectDialog` asks for the border's width and dash too.
- The Rect menu of `DrawBar` picks a preset of `drawing.RECTSETS` (BRK, MB,
  FVG, IFVG+, IFVG-: colors, fill, middle line, label), kept in
  `ImageView.rectpreset` for the next rectangles; with rectangles selected
  it changes them, in one undo step.
- Text boxes have a `style` (normal, bold, slant, boldslant), a `border`
  and a `bg` color ("" for none); old files without them stay framed on
  white. `drawing.TEXTSETS` holds the built-in looks (note, plain,
  bigblue), shown in the Text menu of `DrawBar` (`BUILTINLOOKS`); new
  text boxes take `presets["text"]`. `TextDialog` edits one (Look… in
  its right click menu) and saves it by name like the other looks.
- Every shape but the text boxes has a `dash` (solid, dash, dot); lines,
  arrows, circles and rectangles a `label` with its `size` and
  `labelcolor`, placed by `labelrect` (lines and circles also by `valign`
  and `align`; a label past the right end is kept on the image by
  `inscene`, and `clipout` keeps the line from crossing it). `PROPS` lists
  what `setprops` changes; `PropsCmd` undoes it. A double click on a line,
  arrow, circle or rectangle calls `ImageView.editshape`, which opens
  `ShapeDialog` or `RectDialog` and applies their `changed` at once,
  putting it back on Cancel. The bar's style and text size apply through
  `setselprops` to what is selected, in one undo step; **Clear** is a
  `DeleteCmd` of every shape. The fib numbers go past the end of each line,
  and lines taken to the edge stop short to leave them room (`xs`).
- `DrawBar.detach` moves the toolbar into a `FloatBar`, a tool window that
  stays on top; `attach`, or closing it, puts it back in the window.

`ImageViewer.drawchanged` compares `view.drawingdata()` with the file and
keeps the drawing in `pending`, by graph path, while they differ; the title
says *(unsaved)* while there is any. `setimage` shows the pending drawing of a
graph, or the saved one. `savedrawings` writes them all
(`savedrawing`: through a temporary file, removing the file when there are no
shapes); `keepdrawings` asks before closing the window, and
`DataWindow.closeEvent` asks it before quitting.

A graph's drawings are in `drawpath(graph)`, the graph's name with `.drw`:

```json
{"version": 1, "shapes": [
  {"kind": "arrow", "p1": [1167.4, 1307.5], "p2": [1494.3, 1097.3], "color": "#e53935", "width": 3.0},
  {"kind": "text", "pos": [800, 150], "text": "EQH sweep", "color": "#1e63d6", "size": 22}
]}
```

## Filters and statistics

![From the filters to the trades shown](img/rb-filter.svg)

A filter is an expression of `query.py`. `Query(text, known, saved, types)`
parses it with a small recursive descent parser: words (regexes of
`RoadBook.namepattern`), `key:value` and `key:[a, b]` terms (`field`, a test
of a trade made when parsing), `#tag`, `@name` (a saved filter, parsed in
place, refusing loops), `!`, `|` and parentheses, into a tree of tuples
(`("word", text, re)`, `("field", key, values, test)`, `("ref", name,
tree)`, `("not", e)`, `("and", [..])`, `("or", [..])`). A bad expression,
an unknown key, or a name the roadbook doesn't have (`known(rb)`) raises
`ValueError`. `render` writes a tree back as text with the parentheses it
needs. `stats.TextFilter` is its old name.

`GRAMMAR` in `query.py` is the grammar, shown here as it is there
(`tests/test_grammars.py` checks this and the manual, and that it names
every key and value of the tables `KEYS`, `DIRS`, `RESULTS` and `DAYS`;
change it with the parser):

```
filter := [or]
or     := and ('|' and)*
and    := not+                # terms one after another: all of them
not    := '!' not | '(' or ')' | term
term   := '@' name            # the filter saved as name
        | '#' word            # short for tag:word
        | key ':' values
        | word                # a whole word of the notes, features, tags
values := '[' value (',' value)* ']' | '"' text '"' | value
key    := 'instrument' | 'instr' | 'i' | 'setup' | 's'
        | 'feature' | 'feat' | 'has' | 'f' | 'tag' | 't' | 'type'
        | 'dir' | 'direction' | 'result' | 'res' | 'day' | 'wday'
        | 'hour' | 'h' | 'since' | 'until' | 'filter'
value  := name                # of instrument, setup, feature, tag, type, filter
        | dir | result | wday | hours | date
dir    := 'long' | 'l' | 'buy' | 'short' | 'sh' | 'sell'
result := 'ok' | 'win' | 'ko' | 'loss' | 'neutral' | 'neut' | 'be'
wday   := 'mon' | 'monday' | 'tue' | 'tuesday' | 'wed' | 'wednesday'
        | 'thu' | 'thursday' | 'fri' | 'fry' | 'friday'
        | 'sat' | 'saturday' | 'sun' | 'sunday'
hours  := hour ['-' hour]     # hour 0 to 23
date   := yymmdd | yyyymmdd | yyyy '-' mm '-' dd
word   := char+               # char: any but blanks and ! | ( ); * any letters
name   := word
text   := any characters but "
```

The filter window's lists edit the expression: `setkey(text, key, yes,
no)` replaces the terms of key that hold at the top (`conjuncts`,
`ownterm`) with `key:[yes]` and `!key:[no]` (for features and tags, one
term per value, all needed), and `keystate` reads them back; `setdate`
and `datestate` do the same for `since:` and `until:`. So the expression is
the filter: it is what `FilterWindow` emits (as a `Query`), what is saved
with a name (`savedfilters`, `[filters]` of `~/lib/roadbook`) and what the
trades tab's box takes. `filterwin.TextFilterEdit` is the line edit for an
expression: it shows errors and emits `edited` after a short pause.
`DataWindow` keeps the window's filter (`winfilter`) and the trades tab's
one (`quickfilter`); `applyfilters` hands the roadbook a function that
runs both and the type toggles (`listfilter`; `rb.setfilter`, `None` when
nothing is filtered), lists the trades table again (`relist`) and
refreshes the calendar and statistics. Code that wants the trades
shown uses `rb.listedtrades()`. `stats.Filter`, the dataclass of criteria
the old window built, is still there for code using it.

Trade types (`Trade.type`, a letter, `D` when a roadbook has none) are
named in the `[tradetypes]` of `~/lib/roadbook` (`tradetypes`); `type:` matches the
letter or name and `tag:` the name too. `Trade.tags` (a set, the last column)
holds tags; `Trade.alltags` adds the `#tags` of the notes, and `tag:`
matches those, the features and the type's name (`Query.tagsof`).

`stats.py` computes values per trade in a `StatUnit` (`tradevalue`), totals
(`StatTotals`, with the profit factor, payoff, best and worst trades, the
largest drawdown and the longest runs), the drawdown after each trade
(`drawdowns`) and aggregations per day, week, month, setup, instrument,
direction, trade type, feature, weekday and hour. `StatsWindow` shows the
statistics of `GROUPS` in the order kept, each title a `Title` that
toggles it when clicked and moves it when dragged onto another; the charts
are sized by the zoom (`sizedw`, `applyzoom`; shift and the wheel in
`ZoomScroll`). `TodayPanel` shows the last day, week and month.

## Backups

`backup.py` keeps one backup per day of a roadbook `/a/b/rb` in
`/a/b/rb.dump/YYMMDD/`. `backedup(dir)` lists what is copied: every `.csv`,
image and `.drw` file under the roadbook, by relative path, so the layout is kept
(`*.csv~`, `*.tmp` and other files are not copied). `makebackup` copies into a
hidden `.YYMMDD.new` directory and only then swaps it with the existing
backup of that day, so a failed backup never destroys the previous one.
`restore` copies a backup's files back over the roadbook, each through a
temporary file and `os.replace`, and leaves alone files the backup doesn't
have. `cleanup` removes all but the newest backup, and `remove` deletes one.

`BackupDialog` is the window for these. It emits `restored` after a restore,
and `DataWindow.reload` then reads the roadbook again from disk.

## Menus, toolbar and settings

`MainMenus` (`menus.py`) builds the menu bar and toolbar from `QAction`s
created by `mkaction`, with platform-standard shortcuts (`QKeySequence.StandardKey`)
and menu roles so Quit and About land in the macOS application menu.

Recent roadbooks are stored in the `[recent]` section of `~/lib/roadbook`
(`prefs.py`; DayJournal reads it with `appconf.rbrecent`) (newest first, at most 10). `addrecent` is called from
`DataWindow.changedata`; `updaterecent` rebuilds the toolbar's roadbook
buttons, and the recent menu is filled each time it opens. `rb.py` opens the
first recent roadbook that still exists. `uniqpaths` keeps each place once
(symbolic links resolved with `realpath`). `upath.py` (the same file as
DayJournal's) has `showpath`, which every path shown goes through: `/u/...`
instead of `$HOME/u/...` when both are the same directory. `RoadBook.load`
keeps the directory and the graphs' paths that way.

Settings live in plain text files in `~/lib`, never in Qt's native place
(a binary plist on macOS) or in dot files. `appconf.py` (the same file in
RoadBook and DayJournal) gives them: `~/lib/roadbook` (a section file, see
below), `~/lib/dayjournal/settings` (QSettings' ini format, a `name = value` line
each), `~/lib/drawing` for the drawing tools of both, and `~/lib/dayjournal/`
for DayJournal's own data (news fetched, indicators imported). The first
time a settings file is used it takes what Qt had kept natively, so
nothing is lost; old data folders are moved in the same way.

RoadBook keeps all its own settings in the one file `~/lib/roadbook`
(`prefs.py`): `[name]` lines, each followed by `key = value` lines, read
and written by `appconf.readsections` and `writesections` (no quoting,
unlike QSettings' ini). `prefs.load(section)`, `save`, `get` and `put`
are all callers use; `HEADERS` has the comment of each section. The folder
`~/lib/roadbook` of older versions is converted once (`prefs.convert`):
renamed to `roadbook.old`, written into the file, and removed only when
the file holds every entry (`holds`); a start after a stop half way goes
on from `roadbook.old`.

In the trades table a double click opens the graphics window and a long
press (`DTableView.setholdedit`, the style's press and hold interval, at
least a double click interval) edits the cell; typing also edits it.

Icons are SVG strings in `icons.py` rendered by `QSvgRenderer`, so they look
the same on every platform: Phosphor duotone ones in the ink of the chrome,
their duotone layer in the accent (`phosphor.duotone`), as DayJournal's.
The chrome's look is `util/look.py` (shared with DayJournal): its colors
(`look.INK`, `look.ACCENT`...), `look.toolbar(tb)`, which gives a toolbar
its style sheet and paints its tool buttons in white boxes (`ToolBoxes`,
a run of them ends at a separator or another widget), and `paintkeys`
for small keys in a box. The draw bar (`util/drawbar.py`) and the file
toolbar (`MainMenus.mktoolbar`) both use it; a dark system look keeps the
system's toolbars.

## The user guide

`helpwin.py` (the same in DayJournal) shows `doc/MANUAL.md` (`guidepath`:
next to the program, or in the bundle, where `rb.spec`'s `datas` puts it with
`doc/img`) in `HelpWindow`, opened by Help ▸ User Guide (`showguide`, one
window, not owned by the main window). `sections` splits the markdown at its
headings for the contents tree; a search keeps the sections whose text,
without markup, has every word, marks every place found
(`setExtraSelections`) and goes through them with `QTextBrowser.find`.
`GuideView.loadResource` shrinks the pictures to fit, and links to
`#anchors` (the Contents) go to their section (`slug`). `addtopics` adds Help ▸ Guide
Topics, an entry per section (levels 2 and 3, `guidetopics`) calling
`gotosection`. On macOS `registerhelpsearch` registers a
`NSUserInterfaceItemSearching` handler (PyObjC, `pyobjc-framework-Cocoa`;
skipped without it), so the Help menu's search box lists the sections that
have the words typed under Help Topics, opens one with `gotosection`, and
Show All Help Topics opens the guide with that search.


## Tutorials

`util/tutor.py` (the same in DayJournal) runs the lessons of Help ▸
Tutorials on the real window. The lessons are data, `doc/TUTORIAL.md`
(`docpath` finds it as `guidepath` finds the guide, and the spec's
`datas` bundles it): a `##` section per lesson, a `###` one per step,
and `@` lines in a small notation read by `parse` and `directive`:
`@do` an action (by its text) or a button, `@point` a widget (an
attribute of the window, dotted, or `Class.attr` of another window
shown), `@wait` a window shown or gone, or a check of the app true or
changed, and `@practice` for a lesson meant for the practice roadbook.
The checks are the app's, `TUTORCHECKS` in `menus.py`: small functions of the window, so
the tutor knows nothing of the app.

`Tutor` is a tool window that stays on top. `go` shows a step:
`hint` says where its action is (`buttonof`, `menupath`, its keys),
`waitfor` connects to its actions' `triggered` (or a button's
`clicked`), and `poll`, every `POLL` ms, sees whether the wait is over,
keeps the `Ring` (a frameless window the mouse goes through) on the
widget meant, connects to a window's button once it is shown, and
`overmodal` makes the tutor the child of a modal dialog while it is up
(else the dialog blocks it), and its own again when the dialog hides.
A step done shows ✓ and goes on after `DONEWAIT`. `addmenu` makes Help
▸ Tutorials. `tests/test_tutorial.py` checks with `problems` that every
action, attribute and check the lessons name is there, so renaming a
button or a menu entry fails the test rather than a lesson.

`practice.py` makes the practice roadbook with `sample.make`
(`sample.py`, the sample of `doc/mkshots.py` too: `RoadBook.mknew` with
its examples, `sampletrades` of the last `WEEKS`, their euros by
`recomputeeuros`, charts drawn by `chart` for the last `CHARTS`,
`drawings` on the last one), in `rbpractice` in the temporary directory.
`menus.addrecent` leaves temporary folders out (`upath.istemp`), so it
never becomes the roadbook RoadBook starts with. `practice.show` opens
it in the window with `openroadbook1`, which asks first about unsaved
changes.

## Conventions

- Tabs for indentation, short lowercase method names (`mkfilter`,
  `refreshnames`), docstrings for anything not obvious.
- Talk between components with signals declared at class level
  (`selected = Signal(object)`); widgets that wrap a model re-emit the
  model's signals.
- Data classes stay free of Qt. Anything shown in a table is a dataclass.
- Explicit imports only (no `import *`).
- Write files atomically through `csv_mapper`; never write a CSV in place.

## Where to make common changes

| To... | Change |
|-------|--------|
| add a field to trades | the `Trade` dataclass, at the end, with a default (and `copy_from`, `old2new` if relevant), `TRADEVIEWORDER`, the `TradeEdit` form and `newdata.py` |
| add a new kind of named table | a dataclass, a `Table` line in `TABLES`, a template in `newdata.py`, an `mknamestbl` call and dock in `DataWindow` |
| add a statistic | an aggregation in `stats.py`, a `Stat` in `statswin.GROUPS` and its widgets in `StatsWindow.mkstat` (or a line in `PERFN` for bars) |
| add a filter criterion | a key in `query.KEYS` and its test in `Query.field` (and `SINGLE` or `MULTI`), and a `ChoiceButton` in `FilterWindow` if it has a list |
| add a menu entry or shortcut | `MainMenus.mkmenubar` |
| change what a trade's colour means | `Trade.result`, which the table, groups and calendar all use |

`opswin.importops` runs `featuresin` (AutoFeatures) on each item's `notes`
and `texts` (the texts drawn in DayJournal) and adds what it finds to the
trade's features. The `{"known"}` answer also has the `roadbook` open, so
DayJournal sends to that one.
