#
# a made up roadbook, no one's: the practice roadbook of the tutorials
# (practice.py) and the screenshots of the manual (doc/mkshots.py). Trades
# from a start to an end date, charts drawn as TradingView's for the last
# ones, drawings on the last chart; the same every time.
#
import json
import os
import random
from datetime import time, timedelta

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen

from data import Dir, RoadBook, Trade

SEED = 2026
CHARTS = 6	# trades with a chart, the last ones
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

def sampletrades(rnd, start, end):
	"""the trades of a sample roadbook, from date start to end (not included)"""
	ts = []
	d = start
	while d < end:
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

def make(r, start, end, seed=SEED):
	"""a sample roadbook in folder r, with the trades of start to end and
	charts for the last CHARTS of them, the last one with drawings; r"""
	rnd = random.Random(seed)
	RoadBook.mknew(r)
	rb = RoadBook()
	rb.load(r)
	rb.trades = []
	for t in sampletrades(rnd, start, end):
		rb.addtrade(t)
	rb.defaultsfortrades()
	rb.recomputeeuros(rb.trades)
	rb.save()
	last = rb.trades[-1]
	for t in rb.trades[-CHARTS:]:
		g = rb.graphpaths(t)[0]
		xs = chart(g, rnd, f"{t.instrument} · 1 · {t.datein:%d %b %Y}")
		t.graf = [g]
		if t is last:
			with open(os.path.splitext(g)[0] + ".drw", "w", encoding="utf-8") as f:
				json.dump(drawings(xs), f)
	rb.save()
	return r
