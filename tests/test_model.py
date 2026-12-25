#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_model.py
# The roadbook on disk (new, saved and loaded again, an old one), names
# kept coherent, filters and the text filter, statistics, AutoFeatures, the
# OCR of a chart (graphocr from text read), and the trade form with a chart
# dropped, read by a fake OCR process. Nothing of the user's is used:
# settings go to a temporary ~/lib.
#
import json
import os
import sys
import tempfile
import time
from datetime import date, time as tm

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and c

D = tempfile.mkdtemp()
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")

import data
from data import Dir, Feature, RoadBook, Setup, Trade
import objtbl
import query
import stats
from stats import Filter, StatTotals, StatUnit, TextFilter

# ---------------------------------------------------------------- on disk

R = os.path.join(D, "rb")
RoadBook.mknew(R)
check(RoadBook.isRoadBook(R) and not RoadBook.isRoadBook(D), "a new roadbook is told from other folders")
rb = RoadBook()
rb.load(R)
check(rb.findInstrument("MNQZ2026") is not None and len(rb.trades) == 1, "a new one knows the instruments, with an example trade")
rb.setups.append(Setup("ICT", "ICT 2022"))
rb.features += [Feature("FVG", "fair value gap", set(), ["gap"]),
	Feature("London", "London's high or low taken", {"ICT"}, []),
	Feature("Rebote", "", {"Otro"}, [])]
def trade(n, d, h, dr, out, has=(), notes="", setup="ICT", instr="NASDAQ"):
	t = Trade(n, instr, setup, d, dr, 1, tm(h, 0), tm(h, 30), 40, 20, out, out * 2, [], notes, set(has))
	t.rb = rb
	return t
rb.trades = [
	trade(1, date(2026, 11, 2), 15, Dir.Long, 40, {"FVG"}, "took the London low, then the gap"),
	trade(2, date(2026, 11, 3), 16, Dir.Short, -20, (), "late entry"),
	trade(3, date(2026, 11, 10), 15, Dir.Long, 5, {"London"}, "breakeven, almost"),
	trade(4, date(2026, 11, 11), 10, Dir.Short, 40, {"FVG", "London"}, "dax open", instr="DAX"),
]
rb.defaultsfortrades()
rb.save()
check(os.path.exists(os.path.join(R, data.TRADESFILE + data.BCK)), "the file before is kept as file~")
text = open(os.path.join(R, data.TRADESFILE), encoding="utf-8").read()
check(text.startswith("TRADE;") and '"took the London low, then the gap"' in text, "trades.csv is readable text, ; separated")
rb2 = RoadBook()
errs = rb2.load(R)
check(not errs and [t.trade for t in rb2.trades] == [1, 2, 3, 4] and rb2.trades[0].has == {"FVG"}
	and rb2.trades[3].instrument == "DAX" and rb2.trades[1].dir == Dir.Short, "saved and loaded again, the same")
check(rb2.findFeature("FVG").aka == ["gap"] and rb2.findFeature("London").setups == {"ICT"}, "features with their aka and setups")
check(rb2.nextId() == 5, "the next trade number")

# an old trades file: the columns before prices, renamed ones
O = os.path.join(D, "old")
RoadBook.mknew(O)
with open(os.path.join(O, data.TRADESFILE), "w", encoding="utf-8") as f:
	f.write("TRADE;INSTRUMENT;SETUP;DATE;DIR;LOTS;TIMEIN;TIMEOUT;TP;STOP;OUT;EUROS;GRAF;NOTES;WITH\n"
		'"1";"DAX";"ICT";"2026-05-04";"Long";"2.0";"09:12";"09:40";"92.0";"18.0";"92.0";"184.0";'
		'"diarygraphs/trade1dax.png";"took equal lows";"FVG"\n'
		'"2";"DAX";"ICT";"2026-05-04";"Short";"1.0";"11:08";"12:02";"45.0";"22.0";"-22.0";"-44.0";"";"";""\n')
old = RoadBook()
errs = old.load(O)
t1 = old.trades[0] if old.trades else None
check(not errs and len(old.trades) == 2 and t1.pricein is None and t1.has == {"FVG"}, "an old trades file loads, without prices")
check(t1.graf == [os.path.join(O, "diarygraphs", "trade1dax.png")] or t1.graf[0].endswith("diarygraphs/trade1dax.png"),
	"its graphs relative to the roadbook: " + str(t1.graf))

# names kept coherent
rb2.renfeature("London", "LDN")
check(rb2.findFeature("LDN") is not None and all("London" not in (t.has or ()) for t in rb2.trades)
	and "LDN" in rb2.trades[2].has, "renaming a feature renames it in the trades")
rb2.rensetup("ICT", "ICT2022")
check(all(t.setup == "ICT2022" for t in rb2.trades) and "ICT2022" in rb2.findFeature("LDN").setups,
	"and a setup, in trades and features")

# ---------------------------------------------------------------- filters and statistics

ts = rb.trades
check([t.trade for t in TextFilter("london").apply(ts)] == [1, 3, 4], "a word in the notes or the features")
check([t.trade for t in TextFilter("london !dax").apply(ts)] == [1, 3], "! is not")
check([t.trade for t in TextFilter("late | breakeven").apply(ts)] == [2, 3], "| is or")
check([t.trade for t in TextFilter("(fvg london) | late").apply(ts)] == [1, 2, 4], "parentheses group")
check([t.trade for t in TextFilter("gap*").apply(ts)] == [1], "* is any letters")
check(len(TextFilter("").apply(ts)) == 4, "an empty text is any trade")
try:
	TextFilter("(a")
	check(False, "a bad expression is refused")
except ValueError:
	check(True, "a bad expression is refused")
f = Filter(musthave={"FVG"}, dirs={Dir.Long})
check([t.trade for t in f.apply(ts)] == [1], "a filter by features and direction")
check([t.trade for t in Filter(instruments={"DAX"}).apply(ts)] == [4], "and by instrument")
check([t.trade for t in Filter(since=date(2026, 11, 5), until=date(2026, 11, 30)).apply(ts)] == [3, 4], "and by dates")
check([t.trade for t in Filter(hours={15}).apply(ts)] == [1, 3], "and by hour")
tot = StatTotals(rb.account, ts, StatUnit.Euros)
check(tot.ntrades == 4 and tot.total == 130 and tot.nok == 2 and tot.nko == 1 and tot.nneutral == 1,
	f"totals: {tot.total} in {tot.ntrades}, {tot.nok} won, {tot.nko} lost, {tot.nneutral} neutral")
labels, values = stats.persetup(ts, StatUnit.Euros, stats.StatKind.Tot)
check(labels == ["ICT"] and values == [130], "per setup: " + str((labels, values)))

# ---------------------------------------------------------------- AutoFeatures

check(rb.featuresin("saw a gap and the London low", "ICT") == {"FVG", "London"}, "features found by name and aka")
check(rb.featuresin("saw a gap and the London low", "Otro") == {"FVG"}, "not those of other setups")
check(rb.featuresin("rebotes", "Otro") == {"Rebote"}, "a final s is optional")
n, _ = rb.autofeatures([ts[1]])
check(ts[1].has == set(), "nothing to add when the notes name none")

# ---------------------------------------------------------------- OCR of a chart, from the text read

import graphocr
def box(x, y, w=200, h=20):
	return (x, y, x + w, y + h)
read = [(box(10, 10), "Micro E-mini Nasdaq-100 Index Futures", 0.9),
	(box(400, 100), "Target: 40,00", 0.9),
	(box(400, 300), "Stop: 20,00", 0.9),
	(box(400, 200), "Cantidad: 2", 0.9),
	(box(10, 500), "ICT setup", 0.8)]
CH = os.path.join(D, "chart.png")
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from PySide6.QtGui import QColor, QImage
img = QImage(800, 600, QImage.Format.Format_RGB32)
img.fill(QColor("white"))
img.save(CH)
pats = [(i.instrument, rx) for i, rx in rb.instrumentpatterns()]
o = graphocr.TradeOCR.OCR(CH, rb.setupNames(), pats, read)
check(o is not None and o.instr == "NASDAQ" and o.ptstp == 40 and o.ptsstop == 20 and o.long and o.size == 2 and o.setup == "ICT",
	"the trade's instrument, target, stop, side, size and setup: " + str(o))
check(o.type is None, "no type read in it")
tw = graphocr.typein
check(tw(["BACKTEST"]) == "B" and tw(["a Back-test of ICT"]) == "B" and tw(["BACKTES7"]) == "B"
	and tw(["backtesting"]) == "B" and tw(["Target: 40", "ICT"]) is None and tw([]) is None
	and tw(["backstep"]) is None, "BACKTEST, or a word like it, names the backtest type")
# where the trade is: its green and red position labels, down to the
# colored entry and exit marks of the time axis under them; not those of
# another pane, far away, nor the labels of a chart with no colors
import cv2
AR = os.path.join(D, "area.png")
ai = QImage(1600, 600, QImage.Format.Format_RGB32)
ai.fill(QColor("white"))
from PySide6.QtGui import QPainter
qp = QPainter(ai)
for (x, y, w, h), c in (((500, 100, 200, 20), "#089981"), ((500, 300, 200, 20), "#f23645"),
		((380, 560, 80, 18), "#089981"), ((560, 560, 80, 18), "#f23645"), ((1500, 560, 80, 18), "#089981")):
	qp.fillRect(x, y, w, h, QColor(c))
qp.end()
ai.save(AR)
aread = [(box(500, 100), "Target: 40,00", 0.9), (box(500, 300), "Stop: 20,00", 0.9),
	(box(380, 560, 80, 18), "lun 26-12-14", 0.9), (box(560, 560, 80, 18), "lun 26-12-14", 0.9),
	(box(1500, 560, 80, 18), "lun 26-12-14", 0.9), (box(100, 560, 80, 18), "lun 26-12-14", 0.9)]
area = graphocr.tradearea(cv2.imread(AR), aread)
check(area == (380, 100, 700, 578), f"the trade in a chart: {area}")
check(graphocr.tradearea(cv2.imread(CH), read) is None and graphocr.tradearea(cv2.imread(AR), []) is None,
	"no trade without colored position labels")
check(graphocr.TradeOCR.OCR(AR, [], pats, aread).area == area, "the OCR says where the trade is")
check(graphocr.boxof([[0, 0], [10, 0], [10, 5], [0, 5]]) == (0, 0, 10, 5) and graphocr.boxof((1, 2, 3, 4)) == (1, 2, 3, 4),
	"boxes as corners or as two points")

# ---------------------------------------------------------------- the trade form

from util import ocrworker
FAKE = os.path.join(D, "fakeocr.py")
with open(FAKE, "w") as f:
	f.write(f"""import json, sys
read = {json.dumps([[list(b), t, c] for b, t, c in read])}
for line in sys.stdin:
	p = line.strip()
	print(json.dumps({{"path": p, "raw": [[t, c] for _, t, c in read], "boxes": [b for b, _, _ in read]}}), flush=True)
""")
ocrworker.ocrcommand = lambda: (sys.executable, [FAKE])
import addedtrades
import tradeform
blank = os.path.join(D, "blank.png")
img.save(blank)
w = tradeform.TradeEdit(rb, None, [CH])
check(w.ocrworker is not None and "Reading" in w.errors.text(), "a chart dropped is read in another process, the form working")
t0 = time.time()
while w.ocrworker is not None and time.time() - t0 < 20:
	app.processEvents()
	time.sleep(0.01)
check(w.ocrworker is None and w.errors.text() == "", "read")
check(w.instrbox.currentText() == rb.instrumentname("NASDAQ") and w.tpbox.text() == "40" and w.stopbox.text() == "20"
	and w.dirbox.currentText() == "Long" and w.sizebox.text() == "2.0" and w.setupbox.currentText() == "ICT",
	f"it fills in the form: {w.instrbox.currentText()} {w.tpbox.text()} {w.stopbox.text()} {w.dirbox.currentText()} {w.sizebox.text()}")
# the tags read take the width of the longest one, the notes the rest
ocrtags = rb.ocrtags
rb.ocrtags = lambda texts, setup: [(x, x, [x]) for x in ("Apertura", "RTHOG", "EQLs", "ce")]
w.show()
app.processEvents()
w0 = w.width()
w.filltags()	# tags read once the window shows: room was kept for them
rb.ocrtags = ocrtags
app.processEvents()
tw = w.tagslist.width()
check(w.notesbox.width() >= 320 and w.notesbox.width() > tw and tw < 180 and w.width() == w0,
	f"notes wide enough: notes {w.notesbox.width()} tags read {tw}, window {w0} -> {w.width()}")
w.notesbox.setPlainText("the London low taken")
w.autofeatures()
check("London" in w.featuresGroup.checked_items(), "AutoFeatures in the form")
w.timeinbox.setTime(tm(15, 0))
w.timeoutbox.setTime(tm(15, 20))
w.outbox.setText("40")
n0 = len(rb.trades)
t = w.edited()
check(t is not None and t.tp == 40 and t.instrument == "NASDAQ" and t.graf and t.has >= {"London"}, "the trade made from it: " + str(t))
addedtrades.drop(rb)	# accepted here, but not added to the roadbook: it would be missed
check(w.capture.isVisible() and w.capture.path == CH and w.capture.trade is None,
	"a new trade shows its capture by the form, all of it when the trade is not found")
w.reject()
from PySide6.QtCore import QPoint, QRectF
w4 = tradeform.TradeEdit(rb, None, [])
w4.show()
check(not w4.capture.isVisible(), "no capture shown until one is added")
w4.showcapture(AR, area)
app.processEvents()
r = w4.capture.mapToScene(w4.capture.viewport().rect()).boundingRect()
check(w4.capture.isVisible() and r.contains(QRectF(380, 100, 320, 478)) and r.width() < 1000,
	f"it starts on the trade: {r}")
w4.capture.zoomstep(QPoint(10, 10))
w4.capture.zoomstep(QPoint(10, 10))
w4.capture.zoomstep(QPoint(10, 10))
check(w4.capture.mapToScene(w4.capture.viewport().rect()).boundingRect() == r, "zoomed in and out, back on the trade")
w4.reject()
w5 = tradeform.TradeEdit(rb, rb.trades[0], [CH])
check(w5.capture is None, "a trade edited shows no capture by the form")
w5.reject()
w2 = tradeform.TradeEdit(rb, None, [CH])
w2.reject()
check(w2.ocrworker is None, "closed while reading, the reading stops")
w3 = tradeform.TradeEdit(rb, None, [])
w3.typebox.setCurrentIndex(w3.typebox.findData("D"))
w3.tOCR = graphocr.TradeOCR(type="B")
w3.pnginfo()
check(w3.typebox.currentData() == "B", "a chart that says BACKTEST makes the trade a backtest")
w3.reject()

# the main window, with the roadbook
from datawin import DataWindow
dw = DataWindow(app, [R])
dw.changedata(rb)
dw.show()
app.processEvents()
check(dw.tradestbl.model.rowCount() >= 4, "the main window shows the trades")

# unsaved changes: only what differs from the roadbook on disk
rb.save()
check(not rb.dirty and rb.changes() == [], "saved, nothing unsaved")
t0 = rb.trades[0]
rb.dirty = True	# as when a trade is edited and left as it was
check(not rb.dirty, "marked dirty with nothing changed, not dirty")
old = t0.lots
t0.lots = old + 1
rb.dirty = True
ch = rb.changes()
check(rb.dirty and len(ch) == 1 and "lots" in ch[0] and f"trade {t0.trade}" in ch[0], f"a change listed: {ch}")
t0.lots = old
check(not rb.dirty, "changed back, not dirty")
rb.trades.append(Trade(trade=999, instrument=t0.instrument, datein=date(2026, 1, 2)))
rb.dirty = True
check(any(c.startswith("added trade 999") for c in rb.changes()), "an added trade listed")
rb.trades.pop()
check(not rb.dirty, "and removed again, not dirty")

# the type column on the color of its toggle, in white
from PySide6.QtCore import Qt as Q
from menus import TYPECOLORS
m = dw.tradestbl.model
col = [f.name for f in m.field_defs].index("type")
row = next(i for i in range(m.rowCount()) if not isinstance(m.entry(i), objtbl.Group) and m.entry(i).type == "D")
ix = m.index(row, col)
check(m.data(ix, Q.ItemDataRole.BackgroundRole).name() == TYPECOLORS["D"]
	and m.data(ix, Q.ItemDataRole.ForegroundRole).name() == "#ffffff", "the type cell is white on its toggle's color")
check(m.data(m.index(row, 0), Q.ItemDataRole.BackgroundRole) is None, "other cells keep theirs")

# the toolbar's trade type toggles
dw.changedata(rb)
types = {a.text(): a for a in dw.menus.typeacts}
check(set(types) >= {"B", "D", "R"} and all(a.isChecked() for a in types.values()), "B D R toggles, all on")
n = len(rb.listedtrades())
types["D"].setChecked(False)
check(all(t.type != "D" for t in rb.listedtrades()) and len(rb.listedtrades()) <= n, "D off hides the demo trades")
types["D"].setChecked(True)
check(len(rb.listedtrades()) == n, "D on again shows them")
rb.trades[0].type = "B"	# a backtest among them
dw.changedata(rb)
dw.stats()
check(any(t.type == "B" for t in dw.today.trades), "Today counts the backtests")
types["B"].setChecked(False)
check(dw.today.trades and all(t.type != "B" for t in dw.today.trades),
	"B off: Today's figures leave the backtests out")
check(all(t.type != "B" for t in dw.statswindow.trades()), "and so do the stats")
types["B"].setChecked(True)
check(len(dw.today.trades) == n, "B on again counts them")
types["B"].setChecked(False)
check(query.hiddentypes() == {"B"}, "the types hidden are kept in ~/lib/roadbook")
dw.changedata(rb)
check(not types["B"].isChecked() and all(t.type != "B" for t in rb.listedtrades()),
	"a roadbook opened keeps B hidden")
dw2 = DataWindow(app, [R])
dw2.changedata(rb)
b2 = [a for a in dw2.menus.typeacts if a.text() == "B"][0]
check(not b2.isChecked() and all(t.type != "B" for t in dw2.tradestbl.model.objects),
	"the next run starts with B hidden")
dw2.close()
types["B"].setChecked(True)
check(query.hiddentypes() == set(), "B on again, nothing hidden kept")
dw.changedata(rb)
check(dw.statswindow.rb is rb, "the stats window counts the roadbook opened")

print("ALL OK" if ok else "FAILED", flush=True)
os._exit(0 if ok else 1)	# as the app ends: PySide's clean up at exit can hang
