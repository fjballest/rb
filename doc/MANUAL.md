# RoadBook user manual

RoadBook is a trading diary. You record each trade with its setup, the
features it had, its result and screenshots of the chart, and then use
filters, statistics and a calendar to learn which setups and features work
for you.

Everything is kept in a *roadbook*: a directory of CSV files plus a
directory of graphs. You can have several roadbooks and switch between them.

## Contents

1. [Getting started](#getting-started)
2. [The main window](#the-main-window)
3. [Trades](#trades)
4. [Adding and editing a trade](#adding-and-editing-a-trade)
5. [Importing operations from TradingView](#importing-operations-from-tradingview)
6. [Setups, features, instruments and currencies](#setups-features-instruments-and-currencies)
7. [Settings](#settings)
8. [Find and replace](#find-and-replace)
9. [The calendar](#the-calendar)
10. [The graphics window](#the-graphics-window)
11. [Filters](#filters)
12. [Statistics](#statistics)
13. [Saving, backups and the files on disk](#saving-backups-and-the-files-on-disk)
14. [Help](#help)
15. [Keyboard reference](#keyboard-reference)

## Getting started

Run `python3 rb.py` from the source directory, or the `rb` executable built
with `pyinstaller --noconfirm rb.spec`.

At start RoadBook opens, in this order:

1. the last roadbook you used, or
2. a roadbook found in `$RBDIR` (or `/u/trade` when `RBDIR` is not set),
   your home directory or your documents directory. If several are found,
   the one named `rb` is preferred. Without `RBDIR`, when there is no `/u`
   directory it looks in `~/u/trade`, and when there is no `~/u` either, in
   `trade` in your documents directory (`~/Documents/trade` on macOS,
   `Documents\trade` on Windows). New, Open and Save As start there too.

To make your first roadbook, use **File ▸ New Roadbook…** (or the **New**
button) and choose a directory and name. It comes with a set of example
instruments, setups and features and one example trade. Edit or delete the
example trade once you add your own.

> The program is young. Keep a backup of your roadbook somewhere else, and
> save often.

## The main window

![main window](img/toolbar.png)

- **Toolbar**: New, Open (its ▾ lists recent roadbooks), Save, Save As and
  Backup, then a toggle for each trade type, **B** (backtest), **D** (demo)
  and **R** (real). Turn one off to hide its trades from the list, the
  calendar, Today and the statistics; it works together with the filters.
  RoadBook remembers them: it starts, and opens any roadbook, with the
  same types hidden as last time. Then comes
  a button for each of your most recent roadbooks. The one that
  is open is highlighted. Click another one to switch. A roadbook reached
  through a symbolic link is listed once. Everywhere RoadBook shows a path
  (window titles, the toolbar, the trade form, Backups), a place that is
  both `$HOME/u/...` and `/u/...` is shown as the shorter `/u/...`.
- **Left tabs**: Trades, Calendar, Setups, Features, Instruments and
  Currencies. The account is in **File ▸ Settings** (see
  [Settings](#settings)).
- **Right panels**:
  - *Trade N Features*: the features of the selected trade, as check boxes.
    Checking or unchecking one changes the trade. It is shown only while
    the Trades tab is (in front, or in a window of its own).
  - *Feature Setups*: the setups the selected feature applies to. It is
    shown only while the Features tab is.
  - *Today*: the trades, OK and KO trades, the share won and the euros of
    the last day with trades, its week and its month; the running total of
    that day and of its week, and a pie of the day's results. Adding a
    trade leaves Today in front.
- The window title shows the roadbook directory and "(unsaved)" when there
  are changes to save: when the roadbook differs from what was last loaded
  or saved. Editing a trade and leaving it as it was, or changing a value
  and then back, leaves nothing to save.

Any tab or panel can be dragged out to float in its own window, or
double-click its title bar. This is handy to see the Calendar and the Trades
side by side. **View ▸ Side Panels** shows or hides the right panels.

**View ▸ Toolbar** shows the buttons of the toolbar and of the graphics
windows with their icons and text, their icons only, or their text only;
the choice is remembered. In the graphics window this covers the zoom
buttons (a magnifier with =, a double arrow, + or −) and the drawing tools,
each with its own icon. A button without an icon keeps its text, and the
roadbooks' buttons keep their names.

### Menus

| Menu | Entries |
|------|---------|
| File | New Roadbook (⌘N), Open Roadbook (⌘O), Open Recent, Save (⌘S), Save As (⌘⇧S), Backups (⌘B), Move Dropped Captures to Trash, Import Operations, DayJournal Folder, Settings (⌘,), Quit (⌘Q) |
| Edit | New Trade (⌘T), Edit Trade (⌘E), Delete Trade, Recompute Euros of Trade, Recompute Euros of Trades Listed, Infer Prices of Trade, Infer Prices of Trades Listed, Find and Replace (⌘F) |
| View | one entry per tab (⌘1 to ⌘6), Expand or Collapse All Trades (⌘⇧E), Graphics (⌘G), Filter (⌘⇧F), Statistics, Toolbar, Side Panels |
| Window | Minimize (⌘M), layouts for the windows shown (Tile ⌥⌘T), the windows shown |
| Help | User Guide (⌘?), About |

On Windows and Linux use Ctrl instead of ⌘. On macOS, Quit and About are in
the application menu, which also has Preferences (the same as File ▸ Settings).

**Window** arranges the windows shown (the main one, the graphics windows and their
copies, filters, statistics) on the screen of the one you are in,
which goes first:

| Entry | What it does |
|-------|--------------|
| Minimize (⌘M) | minimizes this window |
| Tile (⌥⌘T) | all the windows as a mosaic: two side by side, three with one wide below, four in a 2×2 grid, and so on |
| Side by Side | all the windows in columns |
| Stacked | all the windows in rows |
| Main on the Left | this window on the left half, the others one over the other on the right |
| Main on Top | this window on the top half, the others side by side below |
| Cascade | all the windows a bit apart, one over the other |
| Fill the Screen, Left Half, Right Half, Top Half, Bottom Half, Center | this window alone |

At the end it lists the windows shown, to bring one to the front. The
other windows keep more or less their order on the screen. A window that
can't get as small as its place keeps its smallest size and stays on the
screen.
On macOS the graphics windows have the Window menu too.

## Trades

![trades](img/trades.png)

The Trades tab lists the trades grouped by **year**, **month** and **week**
(ISO week numbers). Each group header shows how many trades it holds and
their total in euros, in green, red or black for a positive, negative or
neutral total.

- Click a group header to collapse or expand it. With the keyboard, move to
  a header and use Enter or Space to toggle it, ← to collapse and → to
  expand.
- The tiny triangle in the top-left corner of the table collapses every
  group (▼) or, when all are collapsed, expands them all again (▶).
- At start only the latest year, month and week are open. When the last
  week has just started (its last trade is on a Monday or Tuesday), the week
  before stays open too.
- Trades are sorted by date and time inside the groups. Trade numbers are
  given by the program and cannot be edited.
- Trade rows are green, red or black by result. A trade is positive when its
  euros (or points, when euros is zero) are above the account's *neutral*
  value, negative when below minus that value, and neutral otherwise.
- The label at the right of the buttons shows the total and the return on
  the account for the trades listed (all of them, or the filtered ones).

Double-click a trade to open its graphics window. To edit a cell in place,
press on it and hold the button down for a moment (or select it and start
typing). Editing the date moves the trade to its new group and keeps it
selected.

Buttons:

| Button | What it does |
|--------|--------------|
| New | opens the trade form for a new trade |
| Del | deletes the selected trade |
| Edit | opens the trade form for the selected trade |
| Find | opens find and replace |
| Graphics | shows the graphs of the selected trade |
| Filter | opens the filter window |
| Stats | opens the statistics window |

You can also drop PNG files on the trades table to start a new trade with
them.

Selecting a trade updates the *Trade Features* panel, moves the calendar to
its day, and refreshes the graphics window if it is open.

### Trade types

The **type** column, after the trade number, says what kind of trade it
is by a letter, in white on the color of its toolbar toggle: **D** demo,
**R** real, **B** backtest. Trades of roadbooks made before there were types are D. The types, their letters and names,
are defined in **File ▸ Settings ▸ Trade Types**. A new trade takes the
type of the last one, or backtest when its capture says BACKTEST, and the
trade form can change it. In filters,
`type:R` or `type:real` asks for a type, and its name works as a tag too
(`#real`, see [Filters](#filters)).

### Tags

The **tags** column, the last one, holds words to search and filter by,
separated by `;` like the features (edit it in place or in the trade
form's **Tags**). A word written as `#word` in the notes is a tag too.
When searching and filtering, features and tags behave the same:
`tag:revenge` (or `#revenge`) finds the trades with that tag, that `#tag`
in the notes, that feature, or that trade type name, and a plain word finds
tags as it finds features.

### Columns

Every table (trades, setups, features, instruments and currencies) lets
you choose its columns:

- Drag a column title to move the column.
- Right click a title for the list of columns: uncheck one to hide it,
  check it to show it again. **Show All Columns** shows them all, and
  **Default Order** puts them back as they were at first.
- Where columns are hidden, a small triangle marks the place on the
  title next to them; click it to show them again (its tooltip names them).

The order and the hidden columns of each table are remembered (in
the `[columns]` of `~/lib/roadbook`). When the trade number is hidden, the group
titles go in the first column shown.

### Prices of a trade

A trade keeps its points (out, to the stop, to the target); its prices are
optional, in the columns **pricein**, **pricestop**, **pricetp** and
**priceout**, after the others, so roadbooks saved before them still load.

**Edit ▸ Infer Prices of Trade** (or **of Trades Listed**) finds them in the
one-minute candles DayJournal keeps, as DayJournal does with a trade sent to
it: the entry is in the candle of its time where the exit candle is its
points out away, and where the candles between them don't reach its stop or
target, in the middle of what that leaves; the stop and the target are their
points from it. The candles come from the DayJournal folder set with **File ▸
DayJournal Folder…** (`~/u/trade/DayJournalNQ` by default), and only for
trades whose instrument is the one of its data (by name or the names it goes
by in the Instruments table, `MNQ*`). A window tells how many changed and why
the others did not. Save keeps them.

The trade form keeps the prices while the times, direction and points stay
the same; changing those clears them. Typing the entry and exit prices in the
form sets them too. With prices, **Journal** sends them to DayJournal, which
then draws the position at them.

## Adding and editing a trade

The trade form has these fields:

| Field | Meaning |
|-------|---------|
| Type | D demo, R real, B backtest... (see [Trade types](#trade-types)) |
| Instrument | what was traded, from the instruments list (you may type a new one) |
| Setup | the setup used, from the setups list (you may type a new one) |
| Date, Time In, Time Out | when the trade was opened and closed |
| Dir | Long or Short |
| Size | size in lots |
| TP Δpts | distance to the take profit, in points |
| Stop Δpts | distance to the stop, in points |
| Out Δpts | points won (positive) or lost (negative) |
| Tp at, Out at, Stop at | optional prices. If you give entry and exit prices, the points are computed from them |
| Euros Out | the money result; if left at zero, it is computed from the points, the size, the instrument's money per point and its currency |
| Graphics | the screenshots of the trade |
| Notes | free text |
| Tags | words to search and filter by, separated by `;` (see [Tags](#tags)) |

Check the features the trade had in the list of the form. The
**AutoFeatures** button below the list checks the features named in the
form's notes, as the Features tab's AutoFeatures does (see below), but only
for this trade and for the setup chosen in the form. It checks features
only, it never unchecks any, and nothing is saved until you press OK. If you
type an instrument, setup or feature that does not exist yet, it is added to
the roadbook when you accept.

On macOS a screenshot can start a new trade from other apps: Finder's
**Open With ▸ RoadBook**, a drop on RoadBook's Dock icon, or **Share ▸
RoadBook** in the Share menu (the one of a screenshot's thumbnail too). The
trade form opens with the images as its graphics, read to fill it in as when
they are dropped on it. A list of trades of TradingView opened that way is
imported (see below). The Share menu entry is a shortcut made once with
`bin/mkshare rb3 RoadBook` (Shortcuts asks to add it, and must allow
running scripts in Settings ▸ Advanced).

When you drop captures on the form, **Tags read** shows next to the notes
the words read from them that name a feature of the setup, or one of its
aka names, or look much like one (a misread `sin muro` for Sin Muros). The
misreads of one feature make a single tag, named by the word read most like
it: Londont, Londdn and London are just London.
Names shorter than five letters are suggested only when read as they are, so
FVG is not taken for IFVG. Hover a tag to see its feature and the other ways
it was read. Click the tags you want, and click one again to drop it;
AutoFeatures checks the features of the tags picked too, as if they were in
the notes. Tags are only suggestions: they are not saved with the trade.

### Screenshots

Drop one or more PNG files on the form. When the trade has no graphs yet,
RoadBook reads them with OCR and picks the one that best looks like a trade
screenshot (a known instrument, TP, stop, result, size, time) as the
*primary* graph, and uses it to fill in empty fields. The others become extra
graphs. The first OCR takes a while because the OCR engine loads then.

A new trade (not one being edited) shows its capture at the right of the
form, as large as it, to check in it what the OCR did not read right. Drag
it to move around it, and zoom in and out as in the graphics window
(scroll, pinch, double click; a third double click goes back). Once read, it
starts on the trade, when the capture shows its position: from its green
and red labels down to the time axis under it, with the entry and exit
marked there; otherwise it shows all of it.

What the OCR looks for, in TradingView captures:

- **Instrument:** the one named most in the capture, by its name or its aka
  expressions (see Instruments below). With the usual ones, MNQ1!, NQ…, Micro
  or E-mini Nasdaq, NASDAX, US100 or USTEC are the NASDAQ; FDAX, FDXM, GER40,
  DE40 or Alemania 40 are the DAX; ES1!, ESZ2025, MESH26 or E-mini S&P 500
  are the SP500.
- **Type:** BACKTEST, or a word read like it (Backtesting, Back-test,
  BACKTES7), anywhere in the capture makes the trade a backtest (**B**).
- **Long or short:** where the position's labels are. A stop below the
  target (or below the entry, the label in the middle) is a long; a stop
  above it is a short.
- **Times:** the labels of the time axis, the green one for the entry and the
  red one for the exit (the latest of each, as charts with longer bars round
  them down), and the trade's date from them. Chart times are turned into
  local time: from the zone the chart shows (*UTC-5*), or New York for the
  Nasdaq when it shows none.

Charts saved by DayJournal (its captures, Take Capture, the charts it
sends for a trade) say what they show inside the PNG: the symbol, day,
time frame, time marks and trades. RoadBook takes the trade from there,
exactly (instrument, long or short, target and stop points, won or lost,
entry and exit times), with no need to guess. A plain screenshot of
DayJournal is read by OCR: the instrument, the day in its title, and its
trade's labels (**Target:** and **Stop:** with their points, the entry's
time green and the exit's red on the time axis), as in TradingView's.

Dropping more files on an existing trade adds them as extra graphs. When you
accept, new graphs are copied into the roadbook as
`diarygraphs/trade<N><instrument>.png` for the primary one and
`trade<N><instrument>.<k>.png` for the others. Graphs that are already in the
roadbook are kept as they are, and existing files are never overwritten.
Because the names carry the trade number, other tools can match graphs to
trades.

When you accept, each file you dropped takes the name of its copy in the
roadbook (`trade320nasdaq.png`), in the folder it is in, so you can tell
the captures already added from those still to do. If there is a file with
that name there, it keeps its own. After saving, RoadBook reads the roadbook on the disk again, and when it has the
trade and a copy of the capture with the same bytes, the file you dropped
is moved to the Trash (the Recycle Bin on Windows), so the Desktop doesn't
fill with captures already kept. If the copy can't be checked or the file
can't be moved, it is left where it was and RoadBook says so. **File ▸ Move
Dropped Captures to Trash** (on at first) turns this off. Paths typed in
the graphs box are never moved.

Until then each trade added is also in a list of its own, the file
`added.txt` of the roadbook. If the roadbook doesn't have one of them when
you save, quit or open another, or when RoadBook starts again after a
crash, it shows which ones and you can **Put Them Back**, with their
captures, or **Forget Them**. Quitting without saving forgets them too.
The captures of a trade forgotten or deleted before saving stay where they
were, with the names they had.

## Importing operations from TradingView or Tradovate

**File ▸ Import Operations…** reads the trades of a CSV TradingView
exports, in Spanish or English: the list of trades (the Strategy Tester's
or paper trading's *List of trades ▸ Export*: a row for the entry and one
for the exit of each trade, under its number), or paper trading's history
of orders (*Order History ▸ Export*), which also has the stop and the
target of each trade: the orders filled open and close each position, and
the stop and the limit (or take profit) placed while it is open are its
stop and its target, as they were last; or Tradovate's *Performance.csv*
(a row per trade, with its buy and its sell, their prices and times,
month/day/year; a short one was sold first; its result as `$(1.40)` for
a loss; a trade of the nano Nasdaq, NNQ, takes the charts and data of
the micro, MNQ). A window lists them, with their day, direction,
entry and exit times and prices, points and result; those the roadbook has
already (the same instrument, day, entry time and direction) say which
trade they are, and can't be checked.

**Several files together.** Dropping (or picking) several CSVs at once
combines them: one list of trades, and files that only add its stops.
With TradingView's list of trades (or history of orders), its *activity
log* of paper trading (*Registro de actividad*, every "Modify position ...
with SL x and TP y" by time) gives each trade the stop and target it was
entered with: the first after its entry fill, not those it was moved to.
With Tradovate's *Performance.csv* or *Position History.csv* (read alike),
its *Orders.csv* gives the bracket stop and target of each trade; that is
the last stop the trade had, so it may have been moved, and its notes say
`(TDV#n, last stop)`. A history of orders dropped with a list of trades
gives its last stops the same way. The other files TradingView exports
(balances, positions, orders) are not needed. The window says how many
trades got a stop so. A trade with no stop known gets the usual one: 20
points for the Nasdaq (5 for the S&P, 40 for the Dow, 20 for the DAX...,
else 0.075% of its price), unless it lost, so it was stopped at its exit;
on the chart, DayJournal places it past the worst price before the exit
when the price went further than that.

Going to one (clicking it, the arrows, or **Previous** and **Next**) shows
it in DayJournal on one m1 chart, with the trade drawn as its position, to
edit it there: draw on it, move its stop and target, and write its notes
in DayJournal's notes form (the notes written here for it show up there).
Going to another one takes the one left as it was left: DayJournal sends
its chart as it is, its notes, the texts drawn and its stop and target,
and keeps what was drawn, to find it again. Its **Graph** column says
which time frame its capture is of, and its **Notes** column has its
notes. So you can move around and edit them freely, then check those to
import and **Import Checked** (which takes the one still being edited as
it is), or close the window; closing it puts DayJournal back as it was,
with nothing of them kept in its journal. Notes can be written here too:
click the **Notes** cell of the one selected, or type on it (clicking the
Notes cell of another one shows it in DayJournal but leaves this window in
front). Clicking a checkbox only checks or unchecks it. The **Setup**
column has the setup each one gets: the one above the list, unless one is
picked for it there (click its cell).

A trade the roadbook has already says which one in the **RoadBook**
column, and its **Notes** cell starts with its notes there. It can be
edited again in DayJournal and checked: **Import Checked** then updates it
(its notes, its stop and target, its graph in place of its first one)
instead of adding it again. **Check All** leaves those out.

**Space** checks the one selected (or click its box; **Check All** and
**Check None**), and **Import Checked** adds those checked as new trades:
the instrument from the symbol (`CME_MINI:MNQZ2026` is MNQ, that is the
NASDAQ by its other names), the setup given above the list (empty for
none), the **Type** given there too (demo for TradingView's paper trading
and real for Tradovate's, unless another one is picked: it goes to all
those imported; a trade sent from DayJournal gets the one picked in its
window), the size, the points out (the target, or the stop for a loss, as
the trade form makes them from the entry and exit prices, or the stop and
target set in DayJournal; a loss with its target keeps that target as its
TP, the one it missed, and the trade form keeps a loss's TP as it is), its
prices and its net result from the file, its notes ended with where it
came from (as in `(TDV#3)`), and the features AutoFeatures finds in its
notes and in the texts drawn. With **Captures from DayJournal**, each one
gets as its graph the capture made when it was edited, or, when it
wasn't, one of its m1 pane that DayJournal makes then (DayJournal must be
running, with the journal of the instrument; if it can't make one, the
import stops there and says why). Save keeps them: until then nothing of
them is in the roadbook, not even their captures, so quitting without
saving leaves the roadbook as it was.

A trade sent from DayJournal's Import Operations gets the features
AutoFeatures finds in its notes and in the texts drawn on its charts there
(text boxes, labels, fib sets such as OTE), for its setup.

The times of the file are those of the TradingView account. **Times in**
picks their time zone; when the DayJournal folder has candles of those
days, the window starts with the one where the prices of the file are in
the candles at their times (this computer's, usually). The trades take
them in this computer's time, as the others.

Instead of the menu, you can drop the file on the main window (or on the
list of trades).

DayJournal has the same **File ▸ Import Operations** (see its manual),
where you step through the trades in its multi-TF view without leaving it,
adjust and draw on each one, write its setup (those of the roadbook are
offered) and notes, and send it here: RoadBook adds it if it hasn't it,
with its capture, setup and notes (ended with the trade's number in the
file, as in `(TV#44)`), and saves it when it had nothing else unsaved, without coming to
the front. If DayJournal sends it for another roadbook than the one open,
RoadBook says so and adds nothing. If it isn't running, DayJournal asks whether to start it
with its last roadbook or with another one you pick, which it then opens.

![A trade imported, with its multi-TF capture](img/import-ops.png)

`python3 util/tvops.py operations.csv` lists the trades of a file without
opening RoadBook.

## Setups, features, instruments and currencies

Each one has its own tab with a table you can edit in place, and New and Del
buttons.

- **Setups**: the kinds of trades you take, with a description.
- **Features**: things a trade may or may not have ("with" or "without"),
  with a description and the setups they apply to. A feature with no setups
  applies to all. Select a feature to edit its setups in the *Feature
  Setups* panel. The **aka** column lists other names for the feature,
  separated by `;` as in the trades' features (for example
  `Primera;1st candle`).
  Two more buttons act on the trades listed (the filtered ones when a
  filter is on). **ClearAll** removes every feature from those trades, after
  asking. **AutoFeatures** reads their notes and adds each feature whose
  name or aka name appears there as a whole word, ignoring case; a feature
  restricted to some setups is only added to trades of those setups. A
  final lowercase `s` is optional, so `EQL` matches `EQLs` (and `EQLs`
  matches `EQL`). In aka names a `*` matches any letters within the word,
  so `EQ*` matches `EQL`, `EQH` and `EQLs`.
- **Instruments**: what you trade. Besides its name it has its currency, the
  money per point (`pipmoney`), the point size and a scale used to normalize
  points between instruments, among others. The **aka** column lists, split
  by `;`, expressions for other names of the instrument, compared ignoring
  case: `*X*` is a word that has X, `X*` one that starts with X, `*X` one
  that ends with X, and `X` the word X; a space also matches no space, so
  `GER 40*` matches GER40. For example `MNQ*;NQ*` for the Nasdaq futures, or
  `SPTRD;ES1!;ESZ2*;MESZ2*` for the SP500. A trade, a typed instrument or an
  OCR'd one that matches an aka gets the instrument's name, so SPTRD becomes
  SP500 and MNQU2026 the NASDAQ. A NASDAQ, DAX or SP500 with no aka gets the
  usual expressions for it.
- **Currencies**: name, forex pair and its rate, used to convert results to
  euros. The rate is read as the pair says, with or without a slash: for
  `EUR/USD` 1.17 it is dollars per euro, so a dollar is 1/1.17 euros; for
  `USD/EUR`, or no pair, it is what one unit is worth in euros. A pair
  without the euro goes through the other currency: with `GBPSEK` 10.92 a
  crown is 1/10.92 pounds, and the pound row says what a pound is in euros.
  **Update**, below the table, sets the rates from the euro's reference
  rates of the day, published by the European Central Bank, each as its
  pair says (GBPSEK gets crowns per pound). It needs the Internet, and
  currencies the ECB has no rate for are left as they were. Recompute the
  euros of the trades afterwards to use the new rates.

The euros of a trade, when left at zero in its form, are its points times
its size times the instrument's money per point, in the instrument's
currency converted to euros: 100 points with 2 contracts of an instrument
at $2 a point are $400. **Edit ▸ Recompute Euros of Trade** does that again
for the selected trade, and **Recompute Euros of Trades Listed** for all the
trades listed (the filtered ones when there is a filter), after asking.
Earlier versions left the money per point out when filling in the euros,
so recompute the trades entered with them.

Renaming a setup, feature, instrument or currency updates every trade (and
feature or instrument) that uses it. Names must be unique and cannot be
empty. Something that is in use cannot be deleted; RoadBook tells you so.

## Settings

**File ▸ Settings** (⌘,; also Preferences in the application menu on macOS) has four tabs:

- **Account**, kept in the roadbook:
  - **Account**: the account size, used for the return percentage.
  - **Neutral**: the result, in euros, below which a trade, a day or a group
    counts as neutral rather than positive or negative.
  - **Fixed risk**: kept in the roadbook. It does not change any
    computation yet.
  - **Copy Graphs**: whether Save As also copies the graphs.
- **Trade Types**: a letter and a name per type of trade (D demo, R real,
  B backtest at first). Add, rename or remove them; trades of a type
  removed keep their letter. The name, one word, is also a tag in filters.
- **Saved Filters**: the filters saved in the filter window, by name, to
  rename, edit or remove them.
- **Open Recent**: the patterns of the roadbook folder names left out of
  Open Recent and of the toolbar's roadbook buttons, separated by commas:
  `*` is any text, `?` one character, `[0-9]` a digit, case ignored; empty,
  none is. By default backups, temporary roadbooks and copies saved before
  a big change: `*back*, *bak*, *bck*, *tmp*, *temp*, *before*, *dump*, *copy*, *.old, *-old`
  and dates like `2026-12-18` in the name.
  **Default Names** puts them back. The roadbooks are still kept as recent
  ones, so they show again when the patterns change.

**Save** keeps the trade types and saved filters, after checking them, and
the names Open Recent hides, in the `[tradetypes]`, `[filters]` and
`[settings]` sections of `~/lib/roadbook`, a plain
text file of `name = value` lines that can also be edited by hand.

## Find and replace

**Edit ▸ Find and Replace** (⌘F) or the **Find** button of any table opens
the find window for the table you are looking at.

- **Find next** and **Find previous** move through the matches, wrapping
  around at the ends. All matches are highlighted in yellow and the current
  one in orange. Matches inside collapsed groups are found too; their groups
  open as needed.
- **Case sensitive** and **Whole words** narrow the search.
- **Replace** changes the current match and moves to the next one.
  **Replace all** changes every match. The status line says how many were
  changed and how many were refused.
- Read-only cells (such as the trade number), invalid values and names that
  are already in use are refused.

Replacing keeps the roadbook coherent. Replacing an instrument, setup or
feature name inside trades adds it to the roadbook if it is new, and
replacing a name in the Setups, Features, Instruments or Currencies tables
renames it everywhere.

## The calendar

![calendar](img/calendar.png)

![year](img/year.png)

The Calendar tab shows the days with trades in green, red or grey for a
positive, negative or neutral daily total (by the same *neutral* rule as
trades). It follows the filter, when there is one.

- **Click a day** to select its first trade in the trades table. The
  graphics window, if open, shows that trade.
- **Double-click a day** to do the same and switch to the Trades tab.
- **Moving to another month** collapses the trades table to show that month.
  Months without trades leave it alone.
- Below the calendar you see the month's total and the clicked day's total.
  Hover over a day to see its total too.

The **Year** tab shows all twelve months of a year with the same colours.
Scroll down to see them all, and use ◀ ▶ to change the year. Each month title
shows its total; click it to show that month in the trades table. Clicking a
day works as in the month view.

## The graphics window

Opened by double-clicking a trade, with the **Graphics** button or **View ▸ Graphics** (⌘G). It shows
the graphs of the selected trade, with the trade's notes beside the buttons
(hover over them to read notes longer than three lines). Its title is
*Trade* and the path of the graph shown.

| Control | What it does |
|---------|--------------|
| Prev, Next or ↑ ↓ | previous or next trade |
| More, or ← → | previous or next graph of the same trade, wrapping around |
| Home, End | first or last trade |
| Real Size | shows the graph at its real size |
| Fit | fits the graph to the window |
| Zoom +, Zoom − | zooms in or out |
| Double click | zooms in, zooms in again, then back to fit, in turns. Zooming keeps the point you clicked under the mouse |
| Two finger double tap, pinch | on a trackpad, zoom like a double click, and in and out |
| Scroll | as on DayJournal's data charts: by the left or right edge it stretches the graph up and down, by the top or bottom edge sideways; elsewhere (the center too) it scrolls. With ⇧, scrolling anywhere zooms around the mouse. A double click by an edge makes it as tall as wide again |
| Drag | moves the graph around when it is larger than the window |
| OS View | opens the graph in the system viewer, with the drawings shown on it, as a PNG at its size |
| Save (⌘S) | saves the drawings |
| Dup | opens a copy of the window, titled *View* and the path of the graph, to see several graphs at once |
| Journal | shows the day of the trade in DayJournal, zoomed on it, drawn as a position: at its prices, when it has them, or else found in DayJournal's candles from its points out, to the stop and to the target |

A window opened with **Dup** stays with the graphs of its trade: Prev, Next,
↑ ↓, Home and End do nothing there, but More and ← → go through the graphs
of the trade, and you can zoom and draw as in the main one. Dup it again for
more of them. Each one keeps its own unsaved drawings; quitting asks about
those of every window.

**Journal** asks DayJournal for the day of the trade: it uses the trade's
instrument, its date and its entry and exit times. DayJournal looks for a
journal whose data is of that instrument (its name, or one of its other
names in the Instruments table, such as `MNQ*` or `NQ*` for NASDAQ),
among the ones open and those it opened last, and shows that day in its
data view. If DayJournal is not running it is started (from Applications on
macOS); if it is, it goes to the day, in the window with that journal, or
opens the journal in a new window. The times are those of the trade, here;
DayJournal draws them in New York time.

The zoom mode sticks: Real Size, Fit or a zoom factor stay in use as you move
through graphs and trades.

### Drawing on the graphs

The toolbar at the top of the graphics window draws on the graph:

| Tool | Key | What it does |
|------|-----|--------------|
| Select | S | click a drawing to select it, shift-click to add more, drag to move them; drag a handle (the small squares on the one selected: a line's ends, a box's corners and sides, a fib's points and right end) to reshape it, a side moving only that side, and shift (or Space held) keeping a line's end or a corner level or plumb; ⌘-drag a drawing to leave a copy of it where you let go; drag the graph itself to move around |
| Pencil | P | draws free hand |
| Line, Arrow | L, A | click one end, then the other (the line follows the mouse), or drag from one to the other; double click the second end to take a line across the graph, or an arrow on to its edge; shift keeps it horizontal or vertical, and the right button drops it |
| Ellipse | C | click its center, then any point of its edge (or drag); shift makes it a circle. Selected, drag its center or the end of a radius (across or up). Double click a line, arrow or ellipse for its color, width, style and label |
| Rect | R | click a corner, then the opposite one (or drag); double click the second one to take it to the right edge; double click it for its fill, middle line and label |
| Text | T | click where the text goes and type; click elsewhere or press Esc to finish. Hold the button down (half a second) on a text selected to write in it again, there (its caret always shows while writing); while writing, a click in the text moves the caret there, even over another drawing. A click on drawings that overlap picks the next one under the mouse. Its menu has looks for the text boxes: **note** (black, framed, on white), **plain** (black, no frame, no background) and **bigblue** (blue, framed, on white, larger), and your own. Double click a text box (or right click ▸ **Look…**) to set its color, **Text size**, **Text style** (Normal, Bold, Slant, Bold slant), **Frame** and **Background** (a color, or none to see through it) with its **Transparency** (16% unless changed; the text and frame stay solid), and type a name in **Save as** to keep it. |
| Fib | F | Fibonacci levels; see below |
| Trade | O | a long or short position: click at the entry, at the stop and at the target; it follows the mouse while you place them, and a right click drops it. It draws the zones to the target (green) and to the stop (red), with the target's R |

After each drawing the tool is Select again, so the next clicks don't draw
another one: **Tab** takes the tool you drew with again (Tab in a tool goes
back to Select). **Space** shows the tools at the mouse, with their menus;
picking one takes it and hides them, and the toolbar stays as it was.
While a point is being placed or dragged, Space held keeps it level or
plumb with the other one, as shift does, and shows no tools. The
wheel on a tool's button pops up its menu of looks (fib sets, rectangles,
lines saved...) centered on the button, with the one in use on it: the
wheel turns the looks through that row, round and round, one at a time,
and a click or Enter takes the one lit; Space, or the mouse leaving it, closes it. The
same goes for the tools Space shows at the mouse: Space on the menu goes
back to them, and Space again closes them. A click elsewhere just closes
them and the menu. Undo
and Redo go back through everything drawn on a graph since RoadBook was
opened, also after showing another graph and coming back.

**Line**, **Arrow** and **Ellipse** open a window when you double click
them, to change their **Color**, **Width** and **Style** (solid, dashed,
dotted) and give them a **Label**, with its **Text size** and **Label
color**. An ellipse can also have a **Fill**, with its color and
**Transparency** (0% hides what is under it), for the inside alone: its
border stays solid; once filled, a click anywhere in it picks it. The label goes **Above**, **Center** (across it; the line stops
around the label) or **Below**, and **Left** (at its left end), **Center**
(in its middle) or **Right**. For lines and arrows, **Right** puts the label
past the right end of the line, kept inside the image.
A line (not an arrow) also has **Extend across the image**: a horizontal
line then goes from the left edge to the right one, a vertical one from top
to bottom, and any other to where it meets the edges. Its ends stay where
they were, for its handles. Extended, **Left** and **Right** put the label
at that end of the line, across it, and the line stops before it (for a
vertical line the form says **Top** and **Bottom**); **Center** keeps it in
the middle of its two points.

To copy drawings, select them and press ⌘C (Ctrl+C elsewhere). ⌘V pastes
them under the mouse, selected, on this image or on another one (in
DayJournal or RoadBook); with the mouse off the image they go a little to
the side of where they were. **Undo** removes them.

A picture on the clipboard (a screenshot copied, an image copied from
another program) is pasted the same way, with ⌘V on the image: it becomes
a drawing of that picture under the mouse (in the middle with the mouse
off the image), as large as it is, or less than half the view each way
when it is larger. Drag it to move it, and a corner to make it larger
or smaller, its aspect kept; Del and **Undo** remove it. On a data chart
its top left corner stays at the time and price where you put it, and
it keeps its size as the chart is zoomed. It is kept with
the drawings (the picture itself, in the drawing's file), so it goes
wherever they go: copied, saved, in captures. Files copied in the Finder
are not pictures to paste: ⌘V in the list still pastes them as captures.

**Rect** draws a rectangle, just its border at first. Double click its
border (anywhere on it once filled) to set:

- **Width** and **Style** (solid, dashed or dotted) of its border;
- **Fill**, with its color and **Transparency** (0% hides what is under it);
- **Line across the middle**, dashed, with its color;
- **Label** (FVG, OB...), aligned **Center**, **Left** or **Right**, written
  across the middle of the rectangle (the middle line stops around it), with
  its **Label color**.

The arrow next to **Rect** picks the kind of rectangle to draw: **Plain**
(just the border, in the drawing color) or one already set up, with its
colors, fill, middle line and label:

| Kind | Looks like |
|------|------------|
| BRK | green border and fill, green middle line |
| MB | green border and fill, green middle line |
| FVG | black border, light orange fill, black middle line |
| IFVG+ | orange border and fill, red middle line |
| IFVG- | blue border, light cyan fill, black middle line |

Picking a kind with rectangles selected changes them to it instead.

In these windows the drawing shows each change at once, colors too while
you pick them; **OK** keeps the result and **Cancel** puts it back as it
was.

**Fib** draws Fibonacci levels. Press on the first point (level 1) and drag
to the second one (level 0), or click one and then the other. Then move the
mouse and click where the lines end, or double click on the second point to
take them to the right edge of the image. While you draw it, a dashed line
shows where the second point (level 0) is. Esc or the right button drops a
fib not finished. Each level has its number just past the right end of its
line, centered on it; lines taken to the edge of the image stop short of it
to leave room for the numbers.
The arrow next to **Fib** picks the levels:

| Set | Levels |
|-----|--------|
| OTE (the default) | 0.5, 0.62, 0.705, 0.79 |
| Quadrants | 0, 0.25, 0.5, 0.75, 1 |
| PO3 | the quadrants and −0.5, −1, −1.5, −2, −2.5, 1.5, 2, 2.5, 3, 3.5 |
| Custom… | a form with 20 levels in two columns: check the ones to draw and type their values |

The custom form starts with all the levels above, and two blank ones, and
remembers what you set. Its **Draw the diagonal** box adds the dashed line
from the first point to the second; the other sets never draw it. Its
**From 2** box starts the lines at the second point instead of the first, so
they go from the second point to where you clicked the third; while you
draw it they still start at the first point, so you see the levels. Picking a
set with fibs selected changes their levels instead. Double click a fib
(on one of its lines) to open its levels, checked, and change them, or
draw its diagonal, or set the **Width**, **Style** and **Color** of its lines,
whether its levels go at the **Right** of the lines or at their **Left**
(**Labels**), their **Size** and style (Normal, Bold, Slant), and whether its lines go on to the right
edge (**Extend right**, as a double click on its last point does); a name
there keeps them in the menu too (all but Extend right). The fib shows
the levels as you check or type them, and so do the fibs selected while the
custom form is open; **OK** keeps them, **Cancel** puts them back, and
**Undo** puts the old ones back. A color picked from the bar's **Color…**
shows on what is selected while you pick it, the same way.

**Clear** in the custom form unchecks all the levels, to start a set from
scratch. Type a short **Name** before OK to keep the levels in the Fib menu,
after the built-in sets, or pick one from its pull-down list (the names in
the menu) to replace it. A name already in the menu, built-in or saved,
asks whether to replace that one; **No** goes back to the form to pick
another. This goes for the looks saved from the other forms too, and for
renaming in **Edit Saved…**; only Plain and Custom can't be used.

Rectangles, lines, arrows and circles can be kept the same way: double click
one, set how it looks, and type a name in **Save as**. Its color, width,
style, fill, middle line and label, with the label's **Text size** and
**Text style** (Normal, Bold, Slant; labels start bold), not its size or
place, go to the menu of its tool, and picking it there draws the next ones like it (or changes the
ones selected). **Plain**, first in each menu, draws with the color, width
and style chosen on the bar. **Edit Saved…** at the end of each menu lists
the ones saved there, to change (**Edit…** opens its form: the levels of
a fib, or the color, style, label... of a rectangle, line, arrow or
circle; **Edit All…** does the same and, on OK, gives the new look to
every drawing that had the old one, on every day and capture: those
shown in one Undo, the others saved at once), rename (double
click) or remove them. The built-in rectangles label in 14, bold. **Edit ▸ Edit Looks…** (in the graphics window) changes many looks at once: on the left a tree
of all the looks (**All**, then each kind, Line, Rect, Text, Fib..., then
each of its looks, built-in and saved) where checking a node checks all
under it; on the right the properties (**Color**, **Line width**, **Line
style**, **Text size**, **Text style**, **Label color**, **Label
placement**, **Label above or below**, **Fib labels**, **Extend**,
**Transparency**, **Text frame**), each with a check to apply it and its
value. Each look checked gets the properties checked that its kind has.
With **Also the drawings made with these looks**, the drawings made with
one of them (those with its label, such as EQHs, or a fib with its
levels; a look with no label goes by all of it) get the properties
checked too, whatever else was changed in them, and with a kind checked
whole (**Line**, or **All**) every drawing of that kind does, whatever
its look. Shown ones can be undone, the others are saved at once.
**Apply** applies and keeps the form open for more changes; **OK** applies
and closes it. The ones saved are kept
sorted by name, ignoring case and punctuation. They are
shared by DayJournal and RoadBook. Lines keep **Extend** too. A fib set's
form there also has its line **Width**, **Style** and **Color**, and so does
the custom form; once a set has its own, the fibs drawn with it use them
instead of the bar's.

The built-in ones (the OTE, Quadrants and PO3 fib sets, and the BRK, MB,
FVG... rectangles) are listed there first, marked built-in: **Edit…**
changes them like the saved ones, and **Remove** puts one back as it came
instead of taking it out of the menu. They can't be renamed or moved.

Click a drawing with the right mouse button for a menu of the
configurations of its kind: the fib sets, or the rectangle looks and the
ones saved for lines, arrows and circles. The one it has is checked, and
picking another changes it to that one (and the others of its kind
selected with it), in one **Undo** step. The bar keeps what it draws next.

The **Detach** button (a window with an arrow out of it) at the start of the drawing buttons detaches them as a
small floating bar that stays on top of every window, so you can keep it
where it suits you. Click it again, or close the bar, to put it back.

**Color** (black at first), the width box (2 px at first), the line style box (solid, dashed, dotted) and the
text size box (**Aa 14** by default, for texts, labels and fib numbers) set
how the next drawings look, and change the ones selected. **Clear** deletes
every drawing on the graph; **Undo** brings them back. **Undo** (⌘Z) and **Redo** (⌘⇧Z) go back and forth through
the changes made to the graph shown; **Delete** (or Del) removes what is
selected and Esc unselects it and goes back to Select. Drawings stay on their
place on the graph when you zoom.

The cursor is a crosshair: a dashed horizontal and vertical line through
the mouse, across the whole graph, so you can see the same level or time at
other places of the graph. It hides while you draw, drag the graph or write
a text, and comes back when you move the mouse again. It is always on.

Press **?** in a window (or **Help ▸ Keyboard Shortcuts** in the main
one) for a popup with its keys: in a graph window those of the drawing
tools and the graph, and the ones that move through the trade's graphs
and the trades; in the main window those of the menus. Any key or click
closes it.

**Hide** on the drawing bar (or H with the graph focused) hides all the
drawings, to see the graph as it is; the button then says **Show**, and
pressing it (or H) brings them back. Hidden drawings are kept and saved, and
stay hidden as you go to other graphs, until you show them, draw something
new or paste drawings.

**Copy** on the drawing bar (⇧⌘C) copies the graph with its drawings to
the clipboard, at its own size, to paste it in a message, a document or
another program.

Drawings are not saved until you press **Save** (⌘S); until then the title
says *(unsaved)*. You can move to other graphs and trades and save them all
later. Closing the window or quitting asks whether to save them. The drawings
of a graph are kept next to it, with its name and the `.drw` extension:
`diarygraphs/trade12dax.png` has its drawings in `diarygraphs/trade12dax.drw`.
A graph with no drawings left has no `.drw` file.

## Filters

A filter is an expression, written in the box of the Trades tab or in the
filter window. Both apply together, to the trades table, its totals, the
calendar and the statistics. An empty box doesn't filter. A wrong
expression turns red and its tooltip says why; the trades stay as they were
until it is fixed. Esc empties the box. Opening another roadbook clears
both filters.

### Expressions

Words look in the trade's notes and features, and *key:values* ask for
what the trade is or has:

| Expression | Trades shown |
|------------|--------------|
| `late entry` | with both words (terms one after another mean *and*) |
| `late \| early` | with either word |
| `!late` | without the word |
| `(a b) \| !(c d)` | with a and b, or without both c and d together |
| `setup:ICT` | of the setup ICT |
| `setup:[ICT, Rebote]` | of either setup |
| `!instrument:[DAX, SP500]` | of neither instrument |
| `feature:FVG feature:London` | with both features |
| `#fomo` or `tag:fomo` | with the tag fomo (tags column, `#fomo` in the notes, or a feature) |
| `type:R`, `#real` | real trades (see [Trade types](#trade-types)) |
| `since:261101 until:261130` | of November 2026 (both days included) |
| `@good` | those of the filter saved as *good* |

A word matches a whole word of the notes, of a feature or of a tag, ignoring case. As
in AutoFeatures, a final lowercase `s` is optional (`eql` finds EQLs) and
`*` matches any letters within a word (`EQ*`). `!` applies to the term or
parenthesis right after it, *and* comes before `|`.

The keys, with their short names, are:

| Key | Values |
|-----|--------|
| `instrument` (`instr`, `i`) | the roadbook's instruments |
| `setup` (`s`) | its setups |
| `feature` (`feat`, `has`, `f`) | its features: `feature:[a, b]` is a trade with a or b |
| `tag` (`t`) | the tags of the tags column, those written in the notes as `#word`, the features and the names of the trade types; `#word` is short for `tag:word` |
| `type` | the trade types, by letter or name |
| `dir` (`direction`) | Long, Short |
| `result` (`res`) | OK, KO, Neutral |
| `day` (`wday`) | Mon, Tue, Wed, Thu, Fri, Sat, Sun |
| `hour` (`h`) | the hour the trade was entered, `9` or a range `9-11` |
| `since`, `until` | a day as `yymmdd`, `yyyymmdd` or `yyyy-mm-dd` |
| `filter` | a saved filter, as `@name` |

Names ignore case, and `*` in one matches any letters (`instrument:NAS*`).
A name the roadbook doesn't have, or a key it doesn't know, is an error.
[Grammar](#grammar) below says it all in a few lines.

### Grammar

The grammar of filters, as `query.py` reads them. `'x'` is the text x,
`[a]` is a or nothing, `a*` none or more of a, `a+` one or more, `a | b`
either, `( )` group and `#` starts a comment. Case is ignored.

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

### The filter window

**Filter** (⌘⇧F) opens the filter window: the expression on top, and below
it a list for each key (instrument, setup, type, direction, result,
features, tags, day and hour) and the dates.

- Click a list's button to open it, and click its values: once for ✓ (the
  trade must be one of these, or have it, for features and tags), again for
  ✗ (it must not), and again for neither. **All ✓**, **All ✗** and **Clear**
  set them all. Click outside the list to close it; the button shows what
  is picked.
- **Since** and **Until** check a day for the trades to start or end with.
- What is picked is written in the expression as it is done
  (`setup:[ICT, Rebote] !instrument:DAX feature:FVG since:261101`), and
  editing the expression shows its terms in the lists, so either can be
  used. Terms the lists can't show (inside `|`, words) are kept as they are.
- The filter applies as you go; the line at the bottom says how many trades
  pass it.
- **Saved** lists the filters saved: pick one to use it. **Save…** keeps the
  expression with a name, **Delete** removes the one picked (not while
  another uses it). A saved filter can be used in any expression as
  `@name`, and the **@** button next to the Trades tab's box lists them.
  They are kept in the `[filters]` of `~/lib/roadbook` and can be edited in
  **Settings**.
- **Clear** removes the filter.

## Statistics

**Stats** opens the statistics window for the trades listed (filtered or
not). It is one page of statistics in groups:

| Group | Statistics |
|-------|-----------|
| Summary | **Totals**: trades, OK, KO and neutral ones with their share, totals and averages; the return on the account, the profit factor (what the OK trades won over what the KO ones lost), the payoff (the average OK trade over the average KO one), the best and worst trades, the largest drawdown (and its days, and its share of the account then) and the longest runs of OK and KO trades |
| Equity | the running total (equity curve), the drawdown (how far the running total is below its high so far, trade by trade), and the running totals of the week and month of the last trade |
| Results | pies of OK, neutral and KO trades: totals, averages and counts, for all the trades and for the last day, week and month |
| Over time | bars per day, week and month (the last 10 with trades), per day of the week and per hour |
| Breakdown | bars per setup, instrument, direction, trade type and feature (a trade counts for each of its features) |

- The radio buttons at the top choose the unit: Euros, points (Pts),
  normalized points (PtsNorm), stop points, successes or failures.
- **Tot**, **Avg** and **Cnt** choose totals, averages and counts in the bars.
- Click the title of a group or of a statistic to hide it (▶) or show it
  again (▼); the title clicked stays where it was on the screen. **Expand All** and **Collapse All** show or hide them all.
- Drag a group's title onto another to move it before (or after, on its
  lower half) that one; a statistic's title moves it inside its group.
  Right click a title for **Default Order**.
- The totals show the counts on the left and the other figures on their
  right; the week and month curves go side by side when next to each
  other. Long curves label a few points of their axis, the first and the
  last among them.
- Shift and the mouse wheel (or **−**, **100%** and **+**) zoom the page,
  which scrolls both ways when it doesn't fit.

The order, what is hidden, the zoom, the unit and the kinds are remembered
in the `[stats]` of `~/lib/roadbook`.

Comparing these with filters on different features is the point of the
program: it shows which features make trades more likely to fail or succeed.

## Saving, backups and the files on disk

**Save** (⌘S) writes the roadbook. Each file is written to a temporary file
first and then put in place, so a crash while saving does not leave half a
file. The previous version of each CSV is kept with a `~` suffix.

**Save As** writes the trades listed (so, with a filter on, only the filtered
ones) to another directory, and copies their graphs when the account's *Copy
Graphs* is set. The open roadbook stays the same.

RoadBook asks before quitting, or opening or creating another roadbook,
with unsaved changes: **Save & Quit** (or **Save & Open**, **Save & Create**)
saves them first, **Quit Without Saving** drops them, and **Cancel** stays.
**Show Changes…** lists what is unsaved, one line per trade, setup,
feature, instrument or currency added, removed or changed (with the fields
changed, old → new), then asks again.
Unsaved drawings on the graphs are asked about the same way.

### Backups

![backups](img/backups.png)

The **Backup** button (or **File ▸ Backups…**, ⌘B) opens the backups window.
Backups of a roadbook at `/a/b/rb` go in `/a/b/rb.dump/`, one directory per
day named `YYMMDD` (for example `261022`). Each one holds a copy of the
roadbook's CSV files, graphs and drawings with the same layout they have in the
roadbook.

- **Back Up Now** makes today's backup. If the roadbook has unsaved changes
  it offers to save them first; otherwise the backup has what is on disk.
  Backing up again the same day replaces that day's backup, so there is only
  one per day. The new backup is written aside and only replaces the old one
  when it is complete.
- **Restore…** (or double-clicking a backup) copies the chosen backup's CSV
  files, graphs and drawings back into the roadbook, after you confirm, and reloads it.
  Changes made since that backup are lost, including unsaved ones. Graph
  files added after the backup are left in place.
- **Del** deletes the selected backup, after you confirm.
- **Clean Up** removes all backups but the newest one, after you confirm.

A roadbook directory holds:

| File | Contents |
|------|----------|
| `account.csv` | the account settings |
| `trades.csv` | the trades |
| `setups.csv` | the setups |
| `features.csv` | the features |
| `activos.csv` | the instruments |
| `divisas.csv` | the currencies |
| `diarygraphs/` | the graphs, as PNG |

The CSV files use `;` as separator and can be opened with a spreadsheet if
everything else fails. Sets and lists inside a cell (features, graphs) are
also separated by `;`. Graphs inside the roadbook are kept as paths relative
to its directory (`diarygraphs/trade12dax.png`), so the roadbook still works
when its directory is moved or renamed; graphs elsewhere keep their full path.
Roadbooks written by older versions (with full paths) are converted when
opened and saved.

RoadBook's own settings, the same for every roadbook, are kept in one
plain text file, `~/lib/roadbook`: a `[section]` line, then its
`name = value` lines, for each of these sections:

| Section | Contents |
|---------|----------|
| `settings` | toolbar style, trade types hidden by the toolbar's toggles (`hiddentypes = B`), DayJournal folder, Move Dropped Captures to Trash |
| `recent` | the roadbooks opened last, newest first |
| `columns` | the order of each table's columns, `-` before those hidden |
| `filters` | the filters saved, `name = expression` |
| `tradetypes` | the trade types, `letter = name` |
| `stats` | the order of the statistics, those hidden, the zoom, unit and kinds |

Older versions kept these in files inside a folder `~/lib/roadbook`. The
first time, RoadBook reads them all into the file and removes the folder,
only once the file holds all it had; if that fails the folder stays as
`~/lib/roadbook.old`. Errors reading or writing them are told on the
standard error.

## Help

**Help ▸ RoadBook User Guide** (⌘?, F1 elsewhere) opens this guide in a window
of its own: its sections on the left, the text on the right. Type in the
search box to list only the sections that have all the words typed; they
are marked in the text, and Return (⇧Return back) or the arrows go from one
place found to the next. Click a section to go to it, and clear the search
to see all of them again.

**Help ▸ Tutorials** has lessons that show RoadBook by doing things with
it: Getting started, Adding a trade, Finding trades, The calendar, The graphics window, Statistics, Setups, features and instruments, and Files, backups and settings. A small window that stays on top says what to do at each
step, an orange ring points at the button or the part of the window
meant, and it says where the action is in the menus and its keys. When
you have done it the step ends by itself; **Next** goes on without doing
it, **Back** goes back and **Lessons** picks another lesson. Over a
dialog (the trade form, say) the window stays usable. The lessons are
best followed on the **practice roadbook** (**Open the Practice Roadbook**,
in the same menu or on a lesson's first page): a month of made-up trades, the last ones with a chart, in a temporary
folder, so nothing of your own changes. It is never a recent roadbook nor
the one RoadBook opens at start. The lessons are the text file
`doc/TUTORIAL.md`, a section each (see DESIGN.md).

**Help ▸ Guide Topics** lists the sections of the guide; pick one to open
the guide there. On macOS, the search box of the Help menu searches the
guide too: type a word and, besides the menu entries for it, **Help Topics**
lists the sections of the guide that have it (those whose titles have it
first). Pick one to open the guide there, or **Show All Help Topics** to
open it with that search.

## Keyboard reference

| Where | Keys | Action |
|-------|------|--------|
| Anywhere | ⌘N, ⌘O, ⌘S, ⌘⇧S, ⌘B, ⌘Q | new, open, save, save as, backups, quit |
| Anywhere | ⌘T, ⌘E | new trade, edit trade |
| Anywhere | ⌘F | find and replace in the table shown |
| Anywhere | ⌘1 … ⌘6 | show a tab |
| Anywhere | ⌘, | settings |
| Anywhere | ⌘G, ⌘⇧F, ⌘⇧E | graphics, filter, expand or collapse all trades |
| Anywhere | ⌘M, ⌥⌘T | minimize, tile the windows |
| Tables | Home, End | scroll to the top or bottom |
| Stats | ⇧ wheel | zoom the page |
| Trades, on a group | Enter, Space, ←, → | toggle, toggle, collapse, expand |
| Graphics window | ← → | previous or next graph of the trade |
| Graphics window | ↑ ↓ | previous or next trade |
| Graphics window | Home, End | first or last trade |
| Graphics window | S, P, L, A, C, R, T, F | select, pencil, line, arrow, circle, rect, text, fib |
| Graphics window | ⌘Z, ⌘⇧Z, Del, Esc | undo, redo, delete the drawings selected, unselect |
| Graphics window | ⌘S | save the drawings |
