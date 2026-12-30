#
# the practice roadbook of the tutorials (Help ▸ Tutorials, util/tutor.py):
# a new roadbook, with its example setups and features, and made up
# trades of the last weeks, some with a chart, in a temporary directory,
# so the lessons can be followed without touching a real roadbook. Being
# temporary, it is never a recent roadbook nor the one RoadBook starts
# with; it is made again once the system removes it.
#
import os
import random
import tempfile
from datetime import date, time, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from data import Dir, RoadBook, Trade

LABEL = "Open the Practice Roadbook"
NAME = "rbpractice"
DAYS = 20		# trading days with trades, up to yesterday
SEED = 7		# the same trades every time
INSTRUMENTS = ("NASDAQ", "DAX", "SP500")
TYPES = "DDDRB"	# demo, demo, demo, real, backtest
CHARTS = 6		# trades with a chart, the last ones
CHARTW, CHARTH = 1200, 700
CANDLES = 80
UP, DOWN = QColor("#2b9a4d"), QColor("#636363")

dir = None	# where it is made: in the temporary directory by default

def where():
	return dir or os.path.join(tempfile.gettempdir(), NAME)

def tradingdays(last, n):
	"""the n days Monday to Friday up to last"""
	out, d = [], last
	while len(out) < n:
		if d.weekday() < 5:
			out.append(d)
		d -= timedelta(days=1)
	return out[::-1]

def trades(rb, days):
	"""[Trade] for days, one or two a day, won and lost"""
	rnd = random.Random(SEED)
	setups = rb.setupNames() or ["ICT2022"]
	feats = rb.featureNames()
	out = []
	for d in days:
		for _ in range(rnd.choice((1, 1, 2))):
			t = Trade()
			t.instrument = rnd.choice(INSTRUMENTS)
			t.setup = rnd.choice(setups)
			t.datein = d
			t.dir = rnd.choice((Dir.Long, Dir.Short))
			t.lots = rnd.choice((1.0, 2.0))
			h = rnd.choice((9, 10, 15, 16))
			m = rnd.randrange(0, 50)
			t.timein = time(h, m)
			t.timeout = time(h, m + rnd.randrange(3, 9))
			t.stop = float(rnd.choice((10, 15, 20)))
			t.tp = t.stop * rnd.choice((1.5, 2, 3))
			won = rnd.random() < 0.55
			t.out = t.tp if won else -t.stop
			t.has = set(rnd.sample(feats, min(len(feats), rnd.randrange(0, 3))))
			t.type = rnd.choice(TYPES)
			t.notes = rnd.choice(("", "", "good entry #patience", "late #fomo", "by the plan"))
			out.append(t)
	return out

def drawchart(path, t, seed):
	"""a made up chart of trade t, its entry marked, as a PNG at path"""
	rnd = random.Random(seed)
	img = QImage(CHARTW, CHARTH, QImage.Format.Format_RGB32)
	img.fill(QColor("white"))
	p = QPainter(img)
	ps, lo, hi = [], None, None
	x = 1000.0
	for _ in range(CANDLES):
		o = x
		x += rnd.gauss(0, 6)
		h, l = max(o, x) + abs(rnd.gauss(0, 3)), min(o, x) - abs(rnd.gauss(0, 3))
		ps.append((o, h, l, x))
		lo = l if lo is None else min(lo, l)
		hi = h if hi is None else max(hi, h)
	w = (CHARTW - 100) / CANDLES
	y = lambda v: 40 + (hi - v) / (hi - lo) * (CHARTH - 80)
	for i, (o, h, l, c) in enumerate(ps):
		cx = 50 + i * w + w / 2
		p.setPen(QPen(QColor("black"), 1))
		p.drawLine(QPointF(cx, y(h)), QPointF(cx, y(l)))
		p.fillRect(QRectF(cx - w * 0.35, y(max(o, c)), w * 0.7, max(1, abs(y(o) - y(c)))), UP if c >= o else DOWN)
	k = CANDLES * 2 // 3
	p.setPen(QPen(QColor("#2962ff"), 2, Qt.PenStyle.DashLine))
	p.drawLine(QPointF(50 + k * w, 30), QPointF(50 + k * w, CHARTH - 30))
	p.setPen(QColor("black"))
	p.drawText(QPointF(20, 24), f"{t.instrument} m1  {t.datein:%a %d %b %Y}  {t.dir.value} at {t.timein:%H:%M}")
	p.end()
	img.save(path)

def make(today=None):
	"""the practice roadbook, made if there is none; its directory"""
	d = where()
	if RoadBook.isRoadBook(d):
		return d
	os.makedirs(d, exist_ok=True)
	RoadBook.mknew(d)
	rb = RoadBook()
	rb.load(d)
	last = (today or date.today()) - timedelta(days=1)
	ts = trades(rb, tradingdays(last, DAYS))
	for t in ts:
		rb.addtrade(t)
	rb.recomputeeuros(ts)
	for i, t in enumerate(ts[-CHARTS:]):
		drawchart(rb.mkgraphpath(t), t, SEED + i)
	rb.save()
	return d

def isin(win):
	"""whether win (RoadBook's window) has the practice roadbook open"""
	rb = getattr(win, "rb", None)
	return rb is not None and rb.dir is not None and os.path.realpath(rb.dir) == os.path.realpath(where())

def show(win):
	"""the practice roadbook opened in win, RoadBook's window (it asks
	first about unsaved changes of the one open); win, or None if it stays"""
	win.openroadbook1(make())
	return win if isin(win) else None
