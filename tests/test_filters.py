#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_filters.py
# The filter language (query.py), the filter window's lists and saved
# filters, trade types, the statistics added (drawdown, profit factor,
# runs, per feature) and the stats window's order and hidden ones, the
# columns of the tables (order, hidden, kept), and the side panels shown
# with their tabs. Settings go to a temporary ~/lib.
#
import os
import sys
import tempfile
from datetime import date, time as tm

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and c

def fails(fn):
	try:
		fn()
	except ValueError as e:
		return str(e)
	return None

D = tempfile.mkdtemp()
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")

import data
import prefs
import query
from data import Dir, Feature, RoadBook, Setup, Trade
from query import Query
from stats import StatTotals, StatUnit, StatKind, drawdowns, maxdrawdown, perfeature, pertype, streaks

R = os.path.join(D, "rb")
RoadBook.mknew(R)
rb = RoadBook()
rb.load(R)
rb.setups += [Setup("ICT", ""), Setup("Rebote", "")]
rb.features += [Feature("FVG", "", set(), []), Feature("London", "", set(), [])]

def trade(n, d, h, dr, out, has=(), notes="", setup="ICT", instr="NASDAQ", type="D"):
	t = Trade(n, instr, setup, d, dr, 1, tm(h, 0), tm(h, 30), 40, 20, out, out * 2, [], notes, set(has))
	t.type = type
	t.rb = rb
	return t
rb.trades = [
	trade(1, date(2026, 11, 2), 15, Dir.Long, 40, {"FVG"}, "took the London low #fomo"),
	trade(2, date(2026, 11, 3), 16, Dir.Short, -20, (), "late entry #fomo #late", type="R"),
	trade(3, date(2026, 11, 10), 9, Dir.Long, -30, {"London"}, "stopped", setup="Rebote"),
	trade(4, date(2026, 11, 11), 10, Dir.Short, 40, {"FVG", "London"}, "dax open", instr="DAX", type="B"),
]
ts = rb.trades
types = query.tradetypes()
known = query.known(rb)
def ids(text, **kw):
	return [t.trade for t in Query(text, known=known, types=types, **kw).apply(ts)]

# ---------------------------------------------------------------- the language

check(ids("london") == [1, 3, 4], "words still look in the notes and features")
check(ids("setup:ICT") == [1, 2, 4] and ids("s:rebote") == [3], "key:value, ignoring case, short keys")
check(ids("instrument:[NASDAQ, DAX]") == [1, 2, 3, 4] and ids("!instrument:[DAX]") == [1, 2, 3],
	"key:[a, b] is one of, ! negates it")
check(ids("feature:FVG feature:London") == [4] and ids("f:[FVG, London]") == [1, 3, 4],
	"features: each term must hold, a list is any of them")
check(ids("dir:short") == [2, 4] and ids("result:KO") == [2, 3] and ids("day:[Mon, Tue]") == [1, 2, 3],
	"direction, result and day of the week")
check(ids("hour:9-10") == [3, 4] and ids("hour:15") == [1], "hours, one or a range")
check(ids("since:261103 until:2026-11-10") == [2, 3], "since: and until: take yymmdd or yyyy-mm-dd")
check(ids("tag:fomo") == [1, 2] and ids("#late") == [2], "#tags in the notes")
ts[2].tags = {"revenge", "tired"}
known = query.known(rb)
check(rb.tagNames() == ["fomo", "late", "revenge", "tired"], "the tags: the tags column and the notes' #tags")
check(ids("#revenge") == [3] and ids("tired") == [3], "the tags column, by tag and as words")
check(ids("tag:FVG") == [1, 4], "features are tags too")
check(ids("type:R") == [2] and ids("type:backtest") == [4] and ids("#demo") == [1, 3],
	"trade types by letter or name, and the name is a tag")
check(ids("setup:ICT (dir:long | result:KO)") == [1, 2], "keys mix with | and ( )")
check(ids("instrument:NAS*") == [1, 2, 3], "* in a value")
check(fails(lambda: Query("setp:ICT")) and "unknown key" in fails(lambda: Query("setp:ICT")), "an unknown key is an error")
check(fails(lambda: Query("setup:Nope", known=known)) is not None, "a name the roadbook lacks is an error")
check(fails(lambda: Query("since:2026")) is not None and fails(lambda: Query("hour:25")) is not None,
	"bad dates and hours are errors")
check(fails(lambda: Query("setup:[ICT, Rebote")) is not None, "a missing ] is an error")
check(fails(lambda: Query("type:Z", types=types)) is not None, "an unknown trade type is an error")
check(fails(lambda: Query("10:30")) is None, "a time as a word is no key")

saved = {"good": "result:OK", "ny": "instrument:NASDAQ @good", "loop": "@loop"}
check(ids("@ny", saved=saved) == [1] and ids("filter:good", saved=saved) == [1, 4], "@name uses a saved filter")
check(fails(lambda: Query("@loop", saved=saved)) is not None and fails(lambda: Query("@nope", saved=saved)) is not None,
	"a filter using itself, or one not saved, is an error")

check(str(Query("a  !( b | c )  setup:[x , y]")) == "a !(b | c) setup:[x, y]", "expressions written back")
check(str(Query("(a | b) c | d")) == "(a | b) c | d", "with the parentheses they need")

# ---------------------------------------------------------------- the window's lists

t = query.setkey("london setup:ICT", "feature", ["FVG", "Big One"], ["X"])
check(t == "london setup:ICT feature:FVG feature:[Big One] !feature:X", "a list sets its terms: " + t)
check(query.keystate(t, "feature") == (["FVG", "Big One"], ["X"]), "and reads them back")
check(query.keystate(t, "setup") == (["ICT"], []), "the others' too")
t2 = query.setkey(t, "setup", [], ["ICT", "Rebote"])
check(t2 == "london !setup:[ICT, Rebote] feature:FVG feature:[Big One] !feature:X", "replacing them in place: " + t2)
check(query.setkey("a | b", "dir", ["Long"], []) == "(a | b) dir:Long", "added to an or")
check(query.keystate("(dir:Long | x)", "dir") == ([], []), "terms inside an or are not the list's")
t3 = query.setdate("a", "since", date(2026, 1, 2))
check(t3 == "a since:260102" and query.datestate(t3, "since") == date(2026, 1, 2), "dates set and read")

# ---------------------------------------------------------------- preferences

prefs.save("filters", {"good": "result:OK", "odd = name": "a"})
text = open(prefs.path(), encoding="utf-8").read()
check("[filters]\n" in text and "good = result:OK" in text and prefs.path().endswith(os.path.join("lib", "roadbook")),
	"saved filters are name = value lines in the [filters] of ~/lib/roadbook")
check(prefs.load("filters") == {"good": "result:OK", "odd name": "a"}, "and read back")
check(query.tradetypes() == {"D": "demo", "R": "real", "B": "backtest"}, "the trade types by default")
query.savetradetypes({"D": "demo", "R": "real", "B": "backtest", "P": "paper"})
text = open(prefs.path(), encoding="utf-8").read()
check(query.tradetypes()["P"] == "paper" and "[tradetypes]" in text and "P = paper" in text
	and prefs.load("filters")["good"] == "result:OK", "trade types kept in the same file, the filters too")

# the folder ~/lib/roadbook of older versions becomes the file
from PySide6.QtCore import QSettings
lib = appconf.LIBDIR
def oldfolder():
	appconf.LIBDIR = tempfile.mkdtemp()
	old = os.path.join(appconf.LIBDIR, "roadbook")
	os.makedirs(old)
	with open(os.path.join(old, "filters"), "w", encoding="utf-8") as f:
		f.write("# saved\nmine = type:R\n")
	s = QSettings(os.path.join(old, "settings"), QSettings.Format.IniFormat)
	s.setValue("recent", ["/u/a b", "/u/c"])
	s.setValue("buttonstyle", "icons")
	s.setValue("trashdropped", False)
	s.sync()
	del s
	return old
old = oldfolder()
check(appconf.rbrecent() == ["/u/a b", "/u/c"], "the roadbooks opened last, read from the old folder")
check(prefs.load("filters") == {"mine": "type:R"} and os.path.isfile(old) and not os.path.exists(old + ".old"),
	"the old folder read into the file, and removed")
check(prefs.get("settings", "buttonstyle") == "icons" and prefs.get("settings", "trashdropped") == "false"
	and list(prefs.load("recent").values()) == ["/u/a b", "/u/c"], "its settings too")
check(appconf.rbrecent() == ["/u/a b", "/u/c"], "and the roadbooks opened last, from the file")
old = oldfolder()
os.rename(old, old + ".old")	# as if RoadBook had stopped there
check(prefs.load("filters") == {"mine": "type:R"} and not os.path.exists(old + ".old"),
	"stopped half way, the next start goes on")
old = oldfolder()
os.rename(old, old + ".old")
with open(old, "w", encoding="utf-8") as f:
	f.write("[filters]\nother = x\n")	# a file that is not the folder's
check(prefs.load("filters") == {"other": "x"} and os.path.isdir(old + ".old"),
	"a file that lacks what the old folder had leaves the folder in place")
appconf.LIBDIR = lib

# old trades files have no type: they are demo
rb.save()
text = open(os.path.join(R, data.TRADESFILE), encoding="utf-8").read()
check("TYPE" in text.splitlines()[0] and "TAGS" in text.splitlines()[0], "the type and tags are columns of trades.csv")
again = RoadBook()
again.load(R)
check(again.trades[2].tags == {"revenge", "tired"} and again.trades[0].tags == set(), "tags saved and loaded")
with open(os.path.join(R, data.TRADESFILE), "w", encoding="utf-8") as f:
	f.write("TRADE;INSTRUMENT;SETUP;DATE;DIR;LOTS;TIMEIN;TIMEOUT;TP;STOP;OUT;EUROS;GRAF;NOTES;WITH\n"
		'"1";"DAX";"ICT";"2026-05-04";"Long";"2.0";"09:12";"09:40";"92.0";"18.0";"92.0";"184.0";"";"x";"FVG"\n')
old = RoadBook()
old.load(R)
check(old.trades and old.trades[0].type == "D", "trades of old roadbooks are D (demo)")

# ---------------------------------------------------------------- statistics

for t in ts:
	t.euros = t.out * 2
dd = drawdowns(ts, StatUnit.Euros)
check(dd == [0, -40, -100, -20], f"the drawdown after each trade: {dd}")
check(maxdrawdown(ts, StatUnit.Euros) == (100, 0, 2), "the largest one, from its high to its low")
check(streaks(ts) == (1, 2), "the longest runs of OK and KO")
tot = StatTotals(rb.account, ts, StatUnit.Euros)
check(abs(tot.profitfactor - 160 / 100) < 1e-9 and tot.best == 80 and tot.worst == -60 and tot.maxdd == 100,
	"profit factor, best, worst and drawdown in the totals")
check(abs(tot.maxddpcent - 100 * 100 / (rb.account.account + 80)) < 1e-9, "the drawdown as a part of the account then")
x, y = perfeature(ts, StatUnit.Euros, StatKind.Cnt)
check(dict(zip(x, y)) == {"FVG": 2, "London": 2, "none": 1}, "per feature, a trade counts for each")
x, y = pertype(ts, StatUnit.Euros, StatKind.Tot)
check(dict(zip(x, y)) == {"B": 80, "D": 20, "R": -40}, "per trade type")

import statswin
check(statswin.moved(["a", "b", "c"], "c", "a") == ["c", "a", "b"] and statswin.moved(["a", "b", "c"], "a", "c", True)
	== ["b", "c", "a"], "moving a group or a statistic before or after another")

# ---------------------------------------------------------------- the windows

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from datawin import DataWindow
rb.trades = ts
rb.save()
dw = DataWindow(app, [R])
dw.changedata(rb)
dw.show()
for _ in range(10):
	app.processEvents()

tbl = dw.tradestbl
tbl.hidecolumn("setup")
check(tbl.view.isColumnHidden(tbl.model.field_pos["setup"]), "a column hidden")
spec = prefs.get("columns", "trades")
check(spec.split()[:4] == ["trade", "type", "instrument", "-setup"], "and remembered: " + spec)
dw2 = DataWindow(app, [R])
check(dw2.tradestbl.view.isColumnHidden(dw2.tradestbl.model.field_pos["setup"]), "the next run starts with it hidden")
dw2.close()
check(tbl.header.hiddenafter(tbl.model.field_pos["instrument"]) == [] and
	tbl.header.hiddenbefore(tbl.model.field_pos["dir"]) == [tbl.model.field_pos["setup"]],
	"the header knows where it is, for its triangle")
tbl.header.moveSection(tbl.header.visualIndex(tbl.model.field_pos["notes"]), 1)
for _ in range(5):
	app.processEvents()
check(tbl.model.colnames()[1] == "notes" and prefs.get("columns", "trades").split()[1] == "notes",
	"a title dragged moves the column, remembered")
tbl.model.toggleall()
check(tbl.view.isColumnHidden(tbl.model.field_pos["setup"]), "hidden columns stay hidden when groups change")
tbl.hidecolumn("trade")
check(tbl.model.labelcol == 1, "group titles go in the first column shown")
tbl.showcolumns([tbl.model.field_pos["setup"], tbl.model.field_pos["trade"]])
check(not tbl.view.isColumnHidden(tbl.model.field_pos["setup"]) and not tbl.hidden, "shown again")
from objtbl import ObjectTable
t2 = ObjectTable(data.tradeexample(), [], lambda: Trade(), data.TRADEVIEWORDER, name="trades")
check(t2.model.colnames()[1] == "notes", "a new table takes the columns kept")

dw.featuresdock.raise_()
for _ in range(10):
	app.processEvents()
check(dw.setupcheckswidget.isVisible() and not dw.featcheckswidget.isVisible(),
	"Feature Setups shown with the features, Trade Features hidden")
dw.tradesdock.raise_()
for _ in range(10):
	app.processEvents()
check(dw.featcheckswidget.isVisible() and not dw.setupcheckswidget.isVisible(), "and the other way with the trades")

from PySide6.QtGui import QAction
fileacts = [a for a in dw.menuBar().actions()[0].menu().actions() if a.text() == "&Settings…"]
check(fileacts and fileacts[0].menuRole() == QAction.MenuRole.NoRole, "Settings stays in the File menu (on macOS too)")
def allacts(m):
	for a in m.actions():
		yield a
		if a.menu():
			yield from allacts(a.menu())
prefs_ = [a.text() for m in dw.menuBar().actions() if m.menu() for a in allacts(m.menu())
	if a.menuRole() in (QAction.MenuRole.PreferencesRole, QAction.MenuRole.TextHeuristicRole)]
check(prefs_ == ["Preferences…"], f"only Preferences can go to the macOS application menu as such: {prefs_}")
dw.filter()
fw = dw.filterwindow
fw.picked("setup", ["ICT"], [])
fw.picked("tag", ["fomo"], [])
check(fw.text.text() == "setup:ICT tag:fomo" and [t.trade for t in rb.listedtrades()] == [1, 2],
	"the window's lists write the filter, which is applied")
fw.text.settext("!instrument:DAX since:261103")
check(fw.buttons["instrument"].no == ["DAX"] and fw.since.isChecked() and [t.trade for t in rb.listedtrades()] == [2, 3],
	"and the filter written shows in the lists and dates")
fw.until.setChecked(True)
check("until:" in fw.text.text(), "a date checked writes its term")
fw.clear()
check(rb.listfilter is None and rb.listedtrades() is rb.trades, "cleared: no filter")
query.savefilters({"oks": "result:OK"})
dw.quicktext.settext("@oks")
check([t.trade for t in rb.listedtrades()] == [1, 4], "the trades tab's box takes saved filters")
dw.quicktext.settext("")

# trades added or deleted while some are hidden: into and out of the roadbook,
# not just its filtered list (they were lost on quit, without a word)
def addtrade(n, type):
	"""add a trade as the + button does, the form accepted"""
	tbl.model.editor = lambda t, filepath: t.copy_from(trade(n, date(2026, 11, 12), 11, Dir.Long, 40, type=type)) or True
	tbl.add_row()
	tbl.model.editor = dw.edittrade
before = list(rb.trades)
for hide, how in ((lambda: dw.showtypes({"B", "R"}), "types hidden"),
		(lambda: dw.quicktext.settext("setup:Rebote"), "a text filter"), (lambda: None, "no filter")):
	rb.save()
	hide()
	for n, type in ((91, "B"), (92, "D")):
		addtrade(n, type)
	check([t.trade for t in rb.trades if t.trade > 90] == [91, 92] and rb.dirty, f"with {how}, trades added are in the roadbook, unsaved")
	check([t.trade for t in rb.listedtrades() if t.trade > 90] == [91, 92], "and listed, whatever their type")
	for n in (91, 92):
		tbl.selectobj(next(t for t in rb.trades if t.trade == n))
		tbl.delete_row()
	check(rb.trades == before and not any(t.trade > 90 for t in rb.listedtrades()), f"with {how}, trades deleted leave the roadbook")
	dw.showtypes(set())
	dw.quicktext.settext("")
import opswin
dw.showtypes({"D"})
opswin.add(dw, trade(93, date(2026, 11, 12), 11, Dir.Long, 40))
check(rb.trades[-1].trade == 93 and rb.dirty, "trades imported with types hidden are in the roadbook too")
rb.trades[:] = before
dw.showtypes(set())

dw.stats()
sw = dw.statswindow
sw.toggle("equity")
sw.drop("group:breakdown", "group:summary", False)
p = prefs.load("stats")
check(p["order"].split()[0] == "breakdown" and "equity" in p["hidden"].split(), "the stats window keeps order and hidden")
sw.setzoom(2.0)
check(prefs.get("stats", "zoom") == "2.00" and all(w.width() >= 600 for w, bw, bh in sw.sized if bw >= 600),
	"and its zoom, sizing the charts")
sw2 = statswin.StatsWindow(rb)
check(sw2.order[0] == "breakdown" and "equity" in sw2.hidden and sw2.zoom == 2.0, "a new one starts as it was left")
sw.setzoom(1.0)
sw.expandall()
sw.resize(1200, 700)
sw.show()
for _ in range(10):
	app.processEvents()
sw.scroll.verticalScrollBar().setValue(sw.scroll.verticalScrollBar().maximum() // 3)
for _ in range(5):
	app.processEvents()
from PySide6.QtCore import QPoint
def ytitle(id):
	return sw.titles[id].mapTo(sw.scroll.viewport(), QPoint(0, 0)).y()
mid = next(i for i in sw.titles if sw.titles[i].kind == "stat" and 0 < ytitle(i) < 600)
y0 = ytitle(mid)
sw.toggle(mid)
y1 = ytitle(mid)
sw.toggle(mid)
check(y0 == y1 == ytitle(mid), f"the title clicked stays in place ({mid}: {y0} {y1})")
check(sw.titles["weekcurve"].mapTo(sw.scroll.widget(), QPoint(0, 0)).y()
	== sw.titles["monthcurve"].mapTo(sw.scroll.widget(), QPoint(0, 0)).y(), "the week and month curves side by side")
from charts import labelsat
check(labelsat(5) == [0, 1, 2, 3, 4] and labelsat(269)[0] == 0 and labelsat(269)[-1] == 268
	and len(labelsat(269)) <= 9, "a few labels on a long axis, the first and the last among them")
sw.hide()
for u in StatUnit:
	sw.setunit(u)
check(True, "every unit makes its statistics")

# Open Recent and the toolbar leave out the roadbooks whose names match the patterns set
import menus
from PySide6.QtWidgets import QPushButton
from settingswin import SettingsDialog
from util.upath import IGNOREDEFAULT
others = [os.path.join(D, n) for n in ("rb.BCK", "rb-before-recovery-261217", "rbtmp", "rb.dump")]
menus.saverecent([R] + others)
def shown():
	dw.menus.fillrecent()
	return [a.text().split()[0] for a in dw.menus.recent.actions() if a.text()][:-1]
check(shown() == [os.path.basename(R)] and dw.menus.candidates()[:1] == [R],
	"backups, temporary roadbooks and copies saved before a change hidden by default")
sd = SettingsDialog(dw)
sd.changed.connect(dw.settingschanged)
sd.refresh()
check(sd.recent.text() == IGNOREDEFAULT, "the names hidden, in the settings")
sd.recent.edit.setText("*.bck, *tmp")
sd.save()
check(menus.recentignore() == ["*.bck", "*tmp"] and shown() == [os.path.basename(R), "rb-before-recovery-261217", "rb.dump"],
	"the names hidden set, case ignored")
sd.recent.edit.setText("")
sd.save()
check(menus.recentignore() == [] and len(shown()) == 5, "empty, none hidden")
[b for b in sd.recent.findChildren(QPushButton) if b.text() == "Default Names"][0].click()
sd.save()
check(sd.recent.text() == IGNOREDEFAULT and len(shown()) == 1, "Default Names hides them again")

print("ALL OK" if ok else "FAILED", flush=True)
os._exit(0 if ok else 1)	# as the app ends: PySide's clean up at exit can hang
