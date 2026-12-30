# RoadBook tutorials

The lessons of **Help ▸ Tutorials**. Each `##` section is a lesson and
each `###` one of its steps; the `@` lines say what a step points at and
what the user does to end it (see `util/tutor.py`). A test opens every
lesson on the practice roadbook and checks that what they name is there
(`tests/test_tutorial.py`), so a lesson can't go stale when a button or a
menu changes. The User Guide (Help ▸ RoadBook User Guide) has the rest.

## Getting started
@practice
These lessons show RoadBook by doing things with it. Each step says what
to do, and an orange ring points at the button or the part of the window
meant. When you have done it the step ends by itself; **Next** goes on
without doing it, and **Back** goes back.

The lessons are best followed on the **practice roadbook**: six weeks of
made-up trades in a temporary folder, so nothing of your roadbooks
changes. When the window is not on it, the button below opens it (Help ▸
Tutorials has it too); the buttons of your roadbooks in the toolbar take
you back to yours.

### The toolbar
@point menus.toolbar
The toolbar has the buttons for the roadbook (New, Open, Save, Save As,
Backup), a toggle for each trade type (**B** backtest, **D** demo, **R**
real) and a button for each roadbook used lately, to switch to it.

### Trade types
@point D
@wait change types
Click **D** to hide the demo trades: they leave the list, the calendar,
Today and the statistics. Click it again to show them.

### The trades
@point tradestbl
@wait change trade
The Trades tab lists the trades by year, month and week, each group
with its count and total. Click a trade to select it.

### Its features
@point featcheckswidget
On the right, **Trade Features** has the features of the trade selected
as check boxes: checking one changes the trade. **Today** has the
results of the last day, its week and its month.

### The keys
@do Keyboard Shortcuts
Press **?** for a popup with every key of the window. Any key or click
closes it.

### The User Guide
@do RoadBook User Guide
The User Guide explains everything in detail. Open it and type in its
search box to find a word.

## Adding a trade
@practice
Each trade has its setup, the features it had, its result and the
screenshots of its chart.

### Open the form
@do New Trade…
**Edit ▸ New Trade…** (⌘T), or **New** under the trades, opens the trade
form. Dropping a screenshot on the trades does it too.

### Fill it in
@point TradeEdit.instrbox
@wait gone TradeEdit
Pick the instrument and the setup, the date, the times and the
direction, and the points: to the take profit (TP), to the stop, and
those won or lost (Out). Check its features in the list, and drop the
screenshots of its chart on **Graphics**: RoadBook reads them (OCR) to
fill the form in. **OK** adds the trade.

### Not saved yet
@point tradestbl
The window title says *unsaved* until the roadbook is saved; the trade
is listed at its date and Today shows it.

### Edit it
@do Edit Trade…
**Edit Trade…** (⌘E), or **Edit** under the trades, opens the form of
the trade selected. A cell can be edited in place too: press on it and
hold the button down a moment, or start typing.

### Save
@do Save
**Save** (⌘S) writes the roadbook. The previous version of each file is
kept with a `~` suffix.

## Finding trades
@practice
A filter is a short expression: what you write in the box of the trades
or in the filter window.

### The box of the trades
@point quicktext
@wait change quickfilter
Type in the box under the trades: `#revisar` (a tag), `setup:ICT2022`,
`instrument:DAX`, `!type:B`. Esc empties it. A wrong expression turns
red and its tooltip says why.

### Saved filters
@point quicktext
The **@** button next to the box lists the filters saved, to use one as
`@name` in any expression.

### The filter window
@do Filter…
**Filter…** (⇧⌘F) opens the filter window: a list for each key
(instrument, setup, type, features, tags, day, hour) and the dates.

### Pick values
@point FilterWindow.text
@wait check filtered
Click a list's button and click its values: once for ✓, again for ✗.
What you pick is written as an expression on top, and the trades follow
it at once. **Save…** keeps it with a name.

### Find and replace
@do Find and Replace…
**Find and Replace…** (⌘F) finds text in the table shown, and replaces
it.

## The calendar
@practice
The calendar shows the days with trades in green, red or grey by their
total.

### Show it
@do Calendar
**View ▸ Calendar** (⌘2) brings the Calendar tab to the front. Any tab
can be dragged out to a window of its own, to see it next to the trades.

### A day
@point calendar
@wait change trade
Click a day to select its first trade; a double click also goes to the
trades. Below are the month's and the day's totals; the **Year** tab
shows the twelve months.

### Back to the trades
@do Trades
**View ▸ Trades** (⌘1) brings the trades back.

## The graphics window
@practice
The graphics window shows the screenshots of a trade, and you draw on
them with the same tools as in DayJournal.

### Pick a trade with a chart
@point tradestbl
@wait change trade
The last trades of the practice roadbook have a chart. Select one of
them.

### Open its graphs
@do Graphics
**Graphics** (⌘G), or a double click on the trade, opens its graphics
window.

### Draw on it
@point ImageViewer.view
@wait change drawings
Pick a tool of the bar on top (Line, Rect, Fib…) and draw on the chart.
Double click a drawing for its color, width and label.

### Save the drawing
@do ImageViewer.save_button
**Save** (⌘S) keeps the drawings of the graph, apart from the image.

### Other trades
@point ImageViewer.next_button
@wait change graphtrade
**Next** and **Prev** (or ↓ and ↑ on the chart) go to the next and
previous trade; the table follows.

### DayJournal
@point ImageViewer.dj_button
**Journal** shows the day of the trade in DayJournal, zoomed on it, in
the journal with data of its instrument. **Dup** opens another window
with this graph, to see several at once.

## Statistics
@practice
The statistics show what works: totals, equity, results by setup,
instrument and feature, for the trades listed (filtered or not).

### Open them
@do Statistics
**View ▸ Statistics**, or **Stats** under the trades, opens the
statistics window.

### Read them
@point StatsWindow.scroll
The radio buttons on top pick the unit (euros, points…); **Tot**,
**Avg** and **Cnt** totals, averages or counts in the bars. Click a
title to hide or show it, drag it onto another to move it. Compare them
with filters on different features: that is the point of RoadBook.

## Setups, features and instruments
@practice
The setups, features, instruments and currencies are tables of their
own, in the tabs of the window.

### Setups
@do Setups
**View ▸ Setups** (⌘3) lists the setups. Add one with **New**, or edit
a name in place: the trades follow.

### Features
@do Features
**View ▸ Features** (⌘4) lists the features. **Feature Setups**, on the
right, says which setups a feature applies to; **AutoFeatures** checks
the features named in the trades' notes.

### Instruments
@do Instruments
**View ▸ Instruments** (⌘5) has each instrument's names (aka), its
currency and its money per point, used to work out the euros.

## Files, backups and settings
@practice
A roadbook is a folder of CSV files and a folder of graphs; RoadBook
keeps its own settings in `~/lib/roadbook`, as plain text.

### Backups
@do Backups…
**Backups…** (⌘B) backs up the roadbook, cleans up old backups and
restores one.

### Import operations
@do Import Operations…
**File ▸ Import Operations…** takes the trades of a list exported from
TradingView or Tradovate, to go through them in DayJournal and import
those you pick, with captures. You can skip this step.

### Settings
@do Settings…
**Settings…** (⌘,) has the account, the trade types, the saved filters
and the roadbooks hidden from Open Recent.

### That's all
@point menus.toolbar
**Help ▸ Tutorials** has these lessons again, and the User Guide all
the rest. Go back to your roadbook with its button in the toolbar:
nothing of the practice roadbook is kept.
