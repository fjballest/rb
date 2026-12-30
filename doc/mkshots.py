#
# The screenshots of the README and the manual, taken again after the UI
# changes: a sample roadbook made up here (no user data), each window
# opened on it and grabbed. Run from the top of the repo:
#
#	QT_QPA_PLATFORM=offscreen python3 doc/mkshots.py [shot...]
#
# with no shots it takes them all; -l lists them. The same tool, the same
# way, is in DayJournal (pyjou doc/mkshots.py).
#
import os
import random
import shutil
import sys
import tempfile
from datetime import date, time, timedelta

TOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, TOP)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
D = os.path.join(tempfile.gettempdir(), "trade")	# as the user's /u/trade, shown in the shots
shutil.rmtree(D, ignore_errors=True)
os.makedirs(D)
os.environ["HOME"] = D	# no recent roadbooks or settings of the user
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)

import json
import backup
import datawin
from data import Dir, RoadBook, Trade

SEED = 2026	# the sample is the same every time
START, END = date(2026, 1, 5), date(2026, 12, 24)
CHARTW, CHARTH = 1600, 900	# the size of a sample chart (a capture)
UP, DOWN, GRID = "#089981", "#f23645", "#eef0f3"	# TradingView's colors

NOTES = (	# the notes of the sample trades, with the words filtered by
	"desde fvg respetado hasta maximos iguales",
	"toma minimos iguales, deja fvg y cambia estructura; entrada en fvg",
	"ifvg tras barrer el maximo de Asia, salida en el 0.5 de la OTE",
	"rechazo del fvg m15 en apertura, objetivo el minimo de Londres",
	"brk del rango de 1ra vela, retroceso al OTE",
	"tras noticias deja ifvg y retrocede hasta el fvg #revisar",
	"silver bullet en fvg, hasta liquidez del dia anterior",
	"entrada tarde, sin desplazamiento: stop",
	"plumas en el fvg, mejor esperar #revisar",
	"cierre por tiempo, sin seguimiento",
)
FEATURES = ("1ra vela", "Apertura", "Plumas", "Cotas", "Mecha", "Corr")

def sampletrades(rnd):
	"""the trades of a sample roadbook, START to END"""
	ts = []
	d = START
	while d < END:
		if d.weekday() < 5:
			for k in range(rnd.choice((0, 0, 1, 1, 2, 3))):
				instr = rnd.choice(("DAX", "DAX", "NASDAQ"))
				h = (9 if instr == "DAX" else 15) + k
				t = Trade(trade=len(ts) + 1, instrument=instr, datein=d, lots=2.0,
					setup=rnd.choice(("ICT2022", "ICT2022", "ICTFVG", "Rebotem15")),
					dir=rnd.choice((Dir.Long, Dir.Short)), timein=time(h, rnd.randrange(60)))
				t.timeout = time(h + rnd.choice((0, 1)), rnd.randrange(60))
				if t.timeout <= t.timein:
					t.timeout = time(h, 59)
				t.stop = float(rnd.randrange(10, 30))
				t.tp = float(rnd.randrange(30, 120))
				ok = rnd.random() < 0.62
				t.out = t.tp if ok else -t.stop
				t.notes = rnd.choice(NOTES[:7] if ok else NOTES[5:])
				t.has = set(rnd.sample(FEATURES, rnd.choice((0, 1, 2))))
				t.type = rnd.choice("DDDDRB")
				ts.append(t)
		d += timedelta(1)
	return ts

def candles(rnd, n, p, step):
	"""n candles (o, h, l, c) of a random walk from p"""
	cs = []
	drift = 0
	for _ in range(n):
		drift = 0.9 * drift + rnd.gauss(0, step / 3)
		c = p + drift + rnd.gauss(0, step)
		h = max(p, c) + abs(rnd.gauss(0, step / 2))
		l = min(p, c) - abs(rnd.gauss(0, step / 2))
		cs.append((p, h, l, c))
		p = c
	return cs

def chart(path, rnd, title, n=160):
	"""a sample capture, as a TradingView chart of n candles"""
	cs = candles(rnd, n, 24000, 6)
	lo, hi = min(c[2] for c in cs), max(c[1] for c in cs)
	img = QImage(CHARTW, CHARTH, QImage.Format.Format_RGB32)
	img.fill(QColor("white"))
	p = QPainter(img)
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	left, top, right, bottom = 10, 40, CHARTW - 80, CHARTH - 30
	y = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top - 20) - 10
	dx = (right - left) / n
	p.setFont(QFont("Inter", 11))
	for k in range(9):
		yy = top + k * (bottom - top) / 8
		p.setPen(QPen(QColor(GRID)))
		p.drawLine(left, int(yy), right, int(yy))
		p.setPen(QColor("#131722"))
		v = lo + (bottom - 10 - yy) / (bottom - top - 20) * (hi - lo)
		p.drawText(right + 8, int(yy) + 4, f"{v:,.1f}")
	for k in range(0, n, 20):
		x = left + k * dx
		p.setPen(QPen(QColor(GRID)))
		p.drawLine(int(x), top, int(x), bottom)
		p.setPen(QColor("#131722"))
		p.drawText(int(x) + 4, bottom + 20, f"{9 + k // 60}:{k % 60:02d}")
	for k, (o, h, l, c) in enumerate(cs):
		col = QColor(UP if c >= o else DOWN)
		x = left + k * dx + dx / 2
		p.setPen(QPen(col, 1))
		p.drawLine(QPointF(x, y(h)), QPointF(x, y(l)))
		p.fillRect(QRectF(x - dx * 0.35, y(max(o, c)), dx * 0.7, max(1, abs(y(o) - y(c)))), col)
	p.setPen(QColor("#131722"))
	p.setFont(QFont("Inter", 14))
	p.drawText(16, 26, title)
	p.end()
	img.save(path)
	return [(left + k * dx + dx / 2, y(c[1]), y(c[2])) for k, c in enumerate(cs)]

def drawings(xs):
	"""the drawings of the sample trade shown in the graphics window: an
	FVG, an IFVG- and a BRK rectangle, OTE levels and a labeled line"""
	def rect(k0, k1, y0, y1, color, label):
		return {"kind": "rect", "rect": [xs[k0][0], y0, xs[k1][0] - xs[k0][0], y1 - y0], "color": color,
			"width": 1, "fill": color, "alpha": 60, "label": label, "align": "center"}
	hi = min(x[1] for x in xs[60:120])
	lo = max(x[2] for x in xs[60:120])
	return {"shapes": [
		rect(30, 70, xs[30][1], xs[30][1] + 30, "#f7a600", "FVG"),
		rect(80, 125, xs[85][2] - 25, xs[85][2], "#2962ff", "IFVG-"),
		rect(100, 150, hi - 8, hi + 8, "#089981", "BRK"),
		{"kind": "fib", "p1": [xs[60][0], lo], "p2": [xs[118][0], hi], "right": round(xs[155][0], 1),
			"extend": False, "diagonal": True, "levels": [0.5, 0.62, 0.705, 0.79], "color": "#e53935", "width": 1},
		{"kind": "line", "p1": [xs[20][0], hi - 40], "p2": [xs[140][0], hi - 40], "color": "#2962ff", "width": 2,
			"label": "maximos iguales", "valign": "above", "align": "center"},
	]}

def sample():
	"""a sample roadbook in D, with charts for the trades of its last day"""
	rnd = random.Random(SEED)
	r = os.path.join(D, "rb")
	RoadBook.mknew(r)
	rb = RoadBook()
	rb.load(r)
	rb.trades = []
	for t in sampletrades(rnd):
		rb.addtrade(t)
	rb.defaultsfortrades()
	rb.recomputeeuros(rb.trades)
	rb.save()
	last = rb.trades[-1]
	for t in rb.trades[-6:]:
		g = rb.graphpaths(t)[0]
		xs = chart(g, rnd, f"{t.instrument} · 1 · {t.datein:%d %b %Y}")
		t.graf = [g]
		if t is last:
			with open(os.path.splitext(g)[0] + ".drw", "w", encoding="utf-8") as f:
				json.dump(drawings(xs), f)
	rb.save()
	for k in (9, 5, 2, 1):	# a few backups, one per day
		backup.makebackup(r, END - timedelta(k))
	return r

def settle(n=30):
	for _ in range(n):
		app.processEvents()

def grab(w, path, crop=None):
	settle()
	img = w.grab()
	if crop:
		img = img.copy(0, 0, *crop)
	img.save(os.path.join(TOP, path))
	print("mkshots:", path, img.width(), "x", img.height())

def mainwin(w, size=(1600, 940)):
	w.resize(*size)
	w.show()
	settle()
	return w

def trades(w, path, size, text=None, crop=None):
	"""the trades tab, with the last trade selected and the text filter"""
	mainwin(w, size)
	if text:
		w.quicktext.settext(text)
		w.setquickfilter(text)
	w.tradesdock.raise_()
	w.tradestbl.selectobj(w.rb.listedtrades()[-1])
	grab(w, path, crop)
	w.quicktext.settext("")
	w.setquickfilter("")

def calendar(w, path, size, tab):
	mainwin(w, size)
	w.calendar.parentWidget().raise_()
	w.calendar.showdate(END - timedelta(3))
	w.calendar.tabs.setCurrentIndex(tab)
	grab(w, path)
	w.calendar.tabs.setCurrentIndex(0)
	w.tradesdock.raise_()

def filterwin(w, path):
	w.filter()
	w.filterwindow.setexpr("fvg setup:[ICT2022, ICTFVG] !feature:Plumas")
	w.filterwindow.resize(1260, 260)
	grab(w.filterwindow, path)
	w.filterwindow.setexpr("")	# the other shots unfiltered
	w.filterwindow.close()

def stats(w, path):
	w.stats()
	w.statswindow.resize(1600, 940)
	grab(w.statswindow, path)
	w.statswindow.close()

def graphics(w, path):
	w.tradegraphics(w.rb.trades[-1])
	g = w.graphwindow
	g.resize(1600, 1000)
	settle()
	g.enable_fit_mode()
	grab(g, path)
	g.close()

def backups(w, path):
	dlg = backup.BackupDialog(w)
	dlg.show()
	grab(dlg, path)
	dlg.close()

# the capture of a trade imported is DayJournal's multi-TF view, taken by
# its doc/mkshots.py, in the clone next to this one
DJSHOT = os.path.join(TOP, "..", "pyjou", "doc", "img", "multitf.png")

def djcapture(w, path):
	if not os.path.exists(DJSHOT):
		print(f"mkshots: {path}: no {DJSHOT} (run doc/mkshots.py multitf in DayJournal)", file=sys.stderr)
		return
	shutil.copy(DJSHOT, os.path.join(TOP, path))
	print("mkshots:", path, "from DayJournal")

SHOTS = {	# name: (file, what takes it)
	"screen1": ("screenshots/screen1.png", lambda w, p: trades(w, p, (1600, 940), "fvg | ifvg")),
	"screen2": ("screenshots/screen2.png", lambda w, p: calendar(w, p, (1600, 940), 0)),
	"screen6": ("screenshots/screen6.png", lambda w, p: calendar(w, p, (1600, 940), 1)),
	"screen3": ("screenshots/screen3.png", filterwin),
	"screen4": ("screenshots/screen4.png", stats),
	"screen5": ("screenshots/screen5.png", graphics),
	"toolbar": ("doc/img/toolbar.png", lambda w, p: trades(w, p, (1400, 940), crop=(1400, 520))),
	"trades": ("doc/img/trades.png", lambda w, p: trades(w, p, (1500, 800))),
	"calendar": ("doc/img/calendar.png", lambda w, p: calendar(w, p, (1500, 800), 0)),
	"year": ("doc/img/year.png", lambda w, p: calendar(w, p, (1500, 800), 1)),
	"backups": ("doc/img/backups.png", backups),
	"import-ops": ("doc/img/import-ops.png", djcapture),
}

def main():
	names = sys.argv[1:] or list(SHOTS)
	if names == ["-l"]:
		for n, (p, _) in SHOTS.items():
			print(n, p)
		return
	bad = [n for n in names if n not in SHOTS]
	if bad:
		sys.exit(f"mkshots: no shot {', '.join(bad)} (-l lists them)")
	r = sample()
	rb = RoadBook()
	rb.load(r)
	w = datawin.DataWindow(app, [r])
	w.changedata(rb)
	for n in names:
		p, fn = SHOTS[n]
		fn(w, p)
	shutil.rmtree(D, ignore_errors=True)

if __name__ == "__main__":
	main()
