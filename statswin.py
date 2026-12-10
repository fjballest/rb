#
# The statistics window and the Today panel of the main window.
#
# The window is one page of statistics in groups (Summary, Equity,
# Results, Over time, Breakdown). A click on the title of a group or of
# a statistic shows or hides it; dragging a title moves it before
# another of its kind. Shift and the wheel (or the buttons) zoom the
# page, which scrolls both ways. The order, what is hidden, the zoom,
# the unit and the kinds are kept in ~/lib/roadbook/stats (prefs.py).
#
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QDrag, QFont
from PySide6.QtWidgets import (
	QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QMenu,
	QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget
)

import prefs
from charts import PieWidget, XYBarWidget, XYPlotWidget, XYStackBarWidget
from stats import (
	Filter, StatKind, StatTotals, StatUnit, drawdowns, perdayofweek, perday, perdirection,
	perfeature, perhour, perinstrument, permonth, perresult, persetup, pertype, perweek,
	tradevaluetots
)

@dataclass
class Stat:
	id: str
	title: str
	tip: str = ""

# the groups and their statistics, in the order shown by default
GROUPS = [
	("summary", "Summary", [
		Stat("totals", "Totals", "counts, totals, averages, profit factor, drawdown, runs"),
	]),
	("equity", "Equity", [
		Stat("curve", "Equity curve", "the running total, trade by trade"),
		Stat("drawdown", "Drawdown", "how far the running total is below its high so far"),
		Stat("weekcurve", "This week", "the running total in the week of the last trade"),
		Stat("monthcurve", "This month", "the running total in the month of the last trade"),
	]),
	("results", "Results", [
		Stat("perresult", "Per result", "OK, neutral and KO trades: total, average and count"),
		Stat("dayresult", "Last day", "the same for the day of the last trade"),
		Stat("weekresult", "Last week", "the same for its week"),
		Stat("monthresult", "Last month", "the same for its month"),
	]),
	("time", "Over time", [
		Stat("perday", "Per day", "the last 10 days with trades"),
		Stat("perweek", "Per week", "the last 10 weeks with trades"),
		Stat("permonth", "Per month", "the last 10 months with trades"),
		Stat("perweekday", "Per day of the week"),
		Stat("perhour", "Per hour", "by the hour the trade was entered"),
	]),
	("breakdown", "Breakdown", [
		Stat("persetup", "Per setup"),
		Stat("perinstrument", "Per instrument"),
		Stat("perdirection", "Per direction"),
		Stat("pertype", "Per trade type", "demo, real, backtest..."),
		Stat("perfeature", "Per feature", "a trade counts for each of its features"),
	]),
]
STATS = {s.id: (g, s) for g, _, ss in GROUPS for s in ss}
GROUPTITLE = {g: t for g, t, _ in GROUPS}
PERFN = {"perday": (perday, 10), "perweek": (perweek, 10), "permonth": (permonth, 10),
	"perweekday": (perdayofweek, None), "perhour": (perhour, None),
	"persetup": (persetup, None), "perinstrument": (perinstrument, None),
	"perdirection": (perdirection, None), "pertype": (pertype, None),
	"perfeature": (perfeature, None)}
WIDE = ("perinstrument", "perfeature", "persetup")	# bars that need room
SMALL = ("weekcurve", "monthcurve")	# side by side when next to each other

MIME = "application/x-roadbook-stat"
PREFS = "stats"
PREFSHEAD = "RoadBook's statistics window: the order of groups and statistics, those hidden, zoom"

def loadprefs():
	"""(group order, {group: stat order}, hidden ids, zoom, unit, kinds)"""
	p = prefs.load(PREFS)
	gids = [g for g, _, _ in GROUPS]
	order = [g for g in p.get("order", "").split() if g in gids]
	order += [g for g in gids if g not in order]
	stats = {}
	for g, _, ss in GROUPS:
		ids = [s.id for s in ss]
		o = [i for i in p.get(g, "").split() if i in ids]
		stats[g] = o + [i for i in ids if i not in o]
	hidden = set(p.get("hidden", "").split())
	try:
		zoom = min(max(float(p.get("zoom", "1")), 0.3), 4.0)
	except ValueError:
		zoom = 1.0
	unit = StatUnit.__members__.get(p.get("unit", ""), StatUnit.Euros)
	kinds = {StatKind.__members__[k] for k in p.get("kinds", "Tot Avg").split() if k in StatKind.__members__}
	return order, stats, hidden, zoom, unit, kinds or {StatKind.Tot}

def saveprefs(order, stats, hidden, zoom, unit, kinds):
	d = {"order": " ".join(order)}
	for g in order:
		d[g] = " ".join(stats[g])
	d["hidden"] = " ".join(sorted(hidden))
	d["zoom"] = f"{zoom:.2f}"
	d["unit"] = unit.name
	d["kinds"] = " ".join(k.name for k in StatKind if k in kinds)
	prefs.save(PREFS, d, PREFSHEAD)

def moved(order, src, dst, after=False):
	"""order with src moved before dst (after it if after)"""
	if src == dst or src not in order or dst not in order:
		return list(order)
	o = [x for x in order if x != src]
	i = o.index(dst) + (1 if after else 0)
	return o[:i] + [src] + o[i:]

class Title(QLabel):
	"""the title of a group or statistic: a click shows or hides it, and
	it can be dragged before another title of its kind"""
	clicked = Signal()
	dropped = Signal(str, str, bool)	# kind:id dragged, kind:id dropped on, after it

	def __init__(self, kind, id, text, level, tip=""):
		super().__init__()
		self.kind, self.id, self.text0, self.level = kind, id, text, level
		self.open = True
		self.press = None
		self.setAcceptDrops(True)
		self.setCursor(Qt.CursorShape.PointingHandCursor)
		f = self.font()
		f.setBold(True)
		if level == 0:
			f.setPointSizeF(f.pointSizeF() * 1.25)
		self.setFont(f)
		bg = "#d7dfeb" if level == 0 else "#eceff5"
		self.setStyleSheet(f"QLabel {{ background: {bg}; padding: 3px 6px; border-radius: 3px; }}")
		self.setToolTip((tip + "\n" if tip else "") + "click to show or hide, drag to move")
		self.setopen(True)

	def setopen(self, o):
		self.open = o
		self.setText(("▼ " if o else "▶ ") + self.text0)

	def key(self):
		return f"{self.kind}:{self.id}"

	def mousePressEvent(self, ev):
		if ev.button() == Qt.MouseButton.LeftButton:
			self.press = ev.position().toPoint()
		super().mousePressEvent(ev)

	def mouseMoveEvent(self, ev):
		if self.press is not None and (ev.position().toPoint() - self.press).manhattanLength() \
				> QApplication.startDragDistance():
			self.press = None
			drag = QDrag(self)
			md = QMimeData()
			md.setData(MIME, self.key().encode())
			drag.setMimeData(md)
			drag.setPixmap(self.grab())
			drag.exec(Qt.DropAction.MoveAction)
			return
		super().mouseMoveEvent(ev)

	def mouseReleaseEvent(self, ev):
		if self.press is not None and ev.button() == Qt.MouseButton.LeftButton:
			self.press = None
			self.clicked.emit()
		super().mouseReleaseEvent(ev)

	def accepts(self, ev):
		if not ev.mimeData().hasFormat(MIME):
			return None
		src = bytes(ev.mimeData().data(MIME)).decode()
		if src.split(":")[0] != self.kind or src == self.key():
			return None
		if self.kind == "stat" and STATS[src.split(":")[1]][0] != STATS[self.id][0]:
			return None	# statistics move within their group
		return src

	def dragEnterEvent(self, ev):
		if self.accepts(ev):
			ev.acceptProposedAction()
		else:
			ev.ignore()

	def dragMoveEvent(self, ev):
		self.dragEnterEvent(ev)

	def dropEvent(self, ev):
		src = self.accepts(ev)
		if not src:
			ev.ignore()
			return
		ev.acceptProposedAction()
		after = ev.position().y() > self.height() / 2
		self.dropped.emit(src, self.key(), after)

class ZoomScroll(QScrollArea):
	"""a scroll area where shift and the wheel zoom"""
	zoomed = Signal(float)	# the factor to zoom by

	def wheelEvent(self, ev):
		if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
			# macOS turns a shifted wheel into a horizontal one
			d = ev.angleDelta().y() or ev.angleDelta().x()
			if d:
				self.zoomed.emit(1.1 ** (d / 120))
			ev.accept()
			return
		super().wheelEvent(ev)

class StatsWindow(QMainWindow):
	PLOTW, PLOTH = 600, 400

	def __init__(self, rb, parent=None):
		super().__init__(parent)
		self.rb = rb
		self.setWindowTitle("Stats")
		self.resize(1400, 850)
		(self.order, self.statorder, self.hidden, self.zoom,
			self.unit, self.kinds) = loadprefs()
		self.sized = []	# (widget, width, height) at zoom 1
		self.titles = {}	# id -> its Title shown

		bar = QHBoxLayout()
		self.unit_bs = {}
		for u in StatUnit:
			b = QRadioButton(u.name)
			b.setChecked(u == self.unit)
			b.clicked.connect(partial(self.setunit, u))
			bar.addWidget(b)
			self.unit_bs[u] = b
		bar.addSpacing(16)
		self.kind_bs = {}
		for k in StatKind:
			b = QPushButton(k.name)
			b.setCheckable(True)
			b.setChecked(k in self.kinds)
			b.setToolTip({"Tot": "totals", "Avg": "averages", "Cnt": "counts"}[k.name] + " in the bars")
			b.clicked.connect(self.kindschanged)
			bar.addWidget(b)
			self.kind_bs[k] = b
		bar.addStretch()
		for text, tip, fn in (("Expand All", "show every statistic", self.expandall),
				("Collapse All", "hide every statistic, leaving the titles", self.collapseall),
				("−", "zoom out (shift and the wheel too)", lambda: self.zoomby(1 / 1.2)),
				("100%", "the usual size", lambda: self.setzoom(1.0)),
				("+", "zoom in (shift and the wheel too)", lambda: self.zoomby(1.2))):
			b = QPushButton(text)
			b.setToolTip(tip)
			b.clicked.connect(lambda _=False, fn=fn: fn())
			bar.addWidget(b)
		self.zoomlabel = QLabel()
		bar.addWidget(self.zoomlabel)

		self.scroll = ZoomScroll()
		self.scroll.setWidgetResizable(True)
		self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
		self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
		self.scroll.zoomed.connect(self.zoomby)

		w = QWidget(self)
		lay = QVBoxLayout(w)
		lay.addLayout(bar)
		lay.addWidget(self.scroll)
		self.setCentralWidget(w)
		self.plotchanged()

	# ---- preferences

	def save(self):
		saveprefs(self.order, self.statorder, self.hidden, self.zoom, self.unit, self.kinds)

	def setunit(self, u):
		self.unit = u
		self.save()
		self.plotchanged()

	def kindschanged(self):
		self.kinds = {k for k, b in self.kind_bs.items() if b.isChecked()}
		if not self.kinds:
			self.kinds = {StatKind.Tot}
			self.kind_bs[StatKind.Tot].setChecked(True)
		self.save()
		self.plotchanged()

	def expandall(self):
		self.hidden = set()
		self.save()
		self.plotchanged()

	def collapseall(self):
		self.hidden = set(STATS) | {g for g, _, _ in GROUPS}
		self.save()
		self.plotchanged()

	def toggle(self, id):
		self.hidden ^= {id}
		self.save()
		self.plotchanged(anchor=id)

	def drop(self, src, dst, after):
		kind, s = src.split(":")
		d = dst.split(":")[1]
		if kind == "group":
			self.order = moved(self.order, s, d, after)
		else:
			g = STATS[s][0]
			self.statorder[g] = moved(self.statorder[g], s, d, after)
		self.save()
		self.plotchanged()

	def titlemenu(self, pos, title):
		m = QMenu(self)
		m.addAction("Expand All", self.expandall)
		m.addAction("Collapse All", self.collapseall)
		m.addSeparator()
		m.addAction("Default Order", self.defaultorder)
		m.exec(title.mapToGlobal(pos))

	def defaultorder(self):
		self.order = [g for g, _, _ in GROUPS]
		self.statorder = {g: [s.id for s in ss] for g, _, ss in GROUPS}
		self.save()
		self.plotchanged()

	# ---- zoom

	def zoomby(self, f):
		self.setzoom(self.zoom * f)

	def setzoom(self, z):
		z = min(max(z, 0.3), 4.0)
		if abs(z - self.zoom) < 1e-3 and self.sized:
			self.zoomlabel.setText(f"{self.zoom * 100:.0f}%")
			return
		# keep the point in the middle of the view where it was
		h, v = self.scroll.horizontalScrollBar(), self.scroll.verticalScrollBar()
		cx = (h.value() + self.scroll.viewport().width() / 2) / max(self.zoom, 1e-3)
		cy = (v.value() + self.scroll.viewport().height() / 2) / max(self.zoom, 1e-3)
		self.zoom = z
		self.applyzoom()
		self.scroll.widget().adjustSize()
		h.setValue(int(cx * z - self.scroll.viewport().width() / 2))
		v.setValue(int(cy * z - self.scroll.viewport().height() / 2))
		self.save()

	def applyzoom(self):
		for w, bw, bh in self.sized:
			w.setFixedSize(max(int(bw * self.zoom), 60), max(int(bh * self.zoom), 40))
		self.zoomlabel.setText(f"{self.zoom * 100:.0f}%")

	def sizedw(self, w, fx=1.0, fy=1.0):
		self.sized.append((w, self.PLOTW * fx, self.PLOTH * fy))
		return w

	# ---- the page

	def trades(self):
		return self.rb.listedtrades() if self.rb else []

	def plotchanged(self, anchor=None):
		"""make the page again; anchor, the id of a title, stays where it
		was in the view (the one clicked), else the scroll stays"""
		h, v = self.scroll.horizontalScrollBar().value(), self.scroll.verticalScrollBar().value()
		old = self.titles.get(anchor) if anchor else None
		oldy = old.mapTo(self.scroll.viewport(), QPoint(0, 0)).y() if old is not None else None
		self.sized = []
		self.titles = {}
		page = QWidget()
		lay = QVBoxLayout(page)
		lay.setAlignment(Qt.AlignmentFlag.AlignTop)
		for g in self.order:
			gt = Title("group", g, GROUPTITLE[g], 0)
			self.wiretitle(gt)
			lay.addWidget(gt)
			if g in self.hidden:
				gt.setopen(False)
				continue
			row = None	# small statistics go side by side in a row
			for sid in self.statorder[g]:
				if sid not in SMALL:
					row = None
				elif row is None:
					row = QHBoxLayout()
					row.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
					lay.addLayout(row)
				box = QVBoxLayout()
				box.setAlignment(Qt.AlignmentFlag.AlignTop)
				self.addstat(box, sid)
				if row is not None:
					row.addLayout(box)
				else:
					lay.addLayout(box)
			if row is not None:
				row.addStretch()
		lay.addStretch()
		self.scroll.setWidget(page)
		self.applyzoom()
		self.scroll.horizontalScrollBar().setValue(h)
		self.scroll.verticalScrollBar().setValue(v)
		new = self.titles.get(anchor) if anchor else None
		if new is not None and oldy is not None:
			page.adjustSize()
			lay.activate()
			y = new.mapTo(page, QPoint(0, 0)).y()
			self.scroll.verticalScrollBar().setValue(y - oldy)

	def addstat(self, box, sid):
		"""the title and charts of a statistic, in box"""
		stat = STATS[sid][1]
		st = Title("stat", sid, stat.title, 1, stat.tip)
		self.wiretitle(st)
		top = QHBoxLayout()
		top.addSpacing(18)
		top.addWidget(st)
		box.addLayout(top)
		if sid in self.hidden:
			st.setopen(False)
			return
		body = QHBoxLayout()
		body.setAlignment(Qt.AlignmentFlag.AlignLeft)
		body.addSpacing(18)
		try:
			for w in self.mkstat(sid):
				body.addWidget(w)
		except Exception as e:	# a statistic that can't be made leaves the others
			import sys
			import traceback
			print(f"rb: statistic {sid}: {e}", file=sys.stderr)
			traceback.print_exc()
			body.addWidget(QLabel(f"can't make it: {e}"))
		body.addStretch()
		box.addLayout(body)

	def wiretitle(self, t):
		self.titles[t.id] = t
		t.clicked.connect(lambda: self.toggle(t.id))
		t.dropped.connect(self.drop)
		t.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
		t.customContextMenuRequested.connect(lambda pos: self.titlemenu(pos, t))

	def kindlist(self):
		return [k for k in StatKind if k in self.kinds]

	def mkstat(self, sid):
		"""the widgets of a statistic"""
		u = self.unit
		trades = self.trades()
		if sid == "totals":
			return [totalswidget(self.rb, trades, u)]
		if sid == "curve":
			return [self.sizedw(self.plot(f"Total {u.name}", tradevaluetots(trades, u)), 2, 1.2)]
		if sid == "drawdown":
			return [self.sizedw(self.plot(f"Drawdown {u.name}", drawdowns(trades, u)), 2, 0.8)]
		if sid == "weekcurve":
			return [self.sizedw(self.plot(f"Week {u.name}", tradevaluetots(Filter.thisweek(trades), u)))]
		if sid == "monthcurve":
			return [self.sizedw(self.plot(f"Month {u.name}", tradevaluetots(Filter.thismonth(trades), u)))]
		if sid in ("perresult", "dayresult", "weekresult", "monthresult"):
			flt = {"perresult": lambda x: x, "dayresult": Filter.thisday,
				"weekresult": Filter.thisweek, "monthresult": Filter.thismonth}[sid]
			ts = flt(trades)
			return [self.sizedw(resultpie(ts, k, u), .65, .65) for k in StatKind]
		fn, nb = PERFN[sid]
		f = 2 if sid in WIDE else 1
		out = []
		for k in self.kindlist():
			title = mktitle(k, u, STATS[sid][1].title)
			if u == StatUnit.Success and k != StatKind.Cnt:
				x, yok = fn(trades, StatUnit.Success, k, nb)
				_, yko = fn(trades, StatUnit.Failure, k, nb)
				w = XYStackBarWidget(["KO", "OK"], title, colors=["red", "green"])
				w.set_data(x, [yko, yok])
			else:
				x, y = fn(trades, u, k, nb)
				w = XYBarWidget(title)
				w.set_data(x, y)
			out.append(self.sizedw(w, f, 1))
		return out

	@staticmethod
	def plot(title, y):
		"""a curve of y, starting from 0 before the first trade"""
		y = [0] + list(y)
		w = XYPlotWidget(title)
		w.set_data([str(i) for i in range(len(y))], y)
		return w

def mktitle(k, u, what):
	if k == StatKind.Cnt or u in (StatUnit.Success, StatUnit.Failure):
		return f"{k.name} {what.lower()}"
	return f"{k.name} {u.name} {what.lower()}"

def resultpie(trades, k, u):
	"""a pie of the OK, neutral and KO trades: total, average or count"""
	if u in (StatUnit.Success, StatUnit.Failure):
		u = StatUnit.Pts
	x, y = perresult(trades, u, k)
	res = dict(zip(x, y))
	vals = [res.get("OK", 0), res.get("Neutral", 0), res.get("KO", 0)]
	title = mktitle(k, u, "per result")
	if k == StatKind.Tot:
		title = f"{sum(y):+.0f} " + title
	if k == StatKind.Avg:
		vals = [abs(v) for v in vals]	# a pie of sizes
	return PieWidget(["OK", "Neut", "KO"], vals, title, colors=["green", "grey", "red"])

def fmt(v, u):
	if v == float("inf"):
		return "∞"
	if u == StatUnit.Euros:
		return f"{v:+,.0f}€"
	return f"{v:+,.1f}"

def totalswidget(rb, trades, u):
	"""the totals of trades as a table of figures"""
	acc = rb.account if rb else None
	t = StatTotals(acc, trades, u)
	w = QFrame()
	w.setFrameShape(QFrame.Shape.StyledPanel)
	g = QGridLayout(w)
	g.setHorizontalSpacing(18)
	bold = QFont()
	bold.setBold(True)
	def cell(r, c, text, b=False, color=None, align=Qt.AlignmentFlag.AlignRight):
		lbl = QLabel(text)
		if b:
			lbl.setFont(bold)
		if color:
			lbl.setStyleSheet(f"color: {color};")
		g.addWidget(lbl, r, c, align)
	for c, h in enumerate(["", "trades", "%", "total", "average"]):
		cell(0, c, h, True)
	rows = [("All", t.ntrades, 100 if t.ntrades else 0, t.total, t.average, None),
		("OK", t.nok, t.okpcent, t.totalok, t.averageok, "darkgreen"),
		("KO", t.nko, t.kopcent, t.totalko, t.averageko, "darkred"),
		("Neutral", t.nneutral, t.neutralpcent, t.totalneutral, t.averageneutral, "grey")]
	for r, (name, n, pc, tot, avg, color) in enumerate(rows, 1):
		cell(r, 0, name, True, color, Qt.AlignmentFlag.AlignLeft)
		cell(r, 1, f"{n}")
		cell(r, 2, f"{pc:.0f}%")
		cell(r, 3, fmt(tot, u), color=color)
		cell(r, 4, fmt(avg, u), color=color)
	more = [
		("Profit factor", "∞" if t.profitfactor == float("inf") else f"{t.profitfactor:.2f}",
			"what the OK trades won over what the KO ones lost"),
		("Payoff", f"{t.payoff:.2f}", "the average OK trade over the average KO one"),
		("Best / worst", f"{fmt(t.best, u)} / {fmt(t.worst, u)}", "the best and the worst trade"),
		("Max drawdown", fmt(-t.maxdd, u) + (f" ({t.maxddpcent:.1f}%)" if t.maxddpcent else "")
			+ (f"  {t.maxddpeak.datein} → {t.maxddlow.datein}" if t.maxddpeak and t.maxddlow
			and t.maxddpeak.datein and t.maxddlow.datein else ""),
			"the largest fall of the running total from a high (and of the account then)"),
		("Longest runs", f"{t.okrun} OK, {t.korun} KO", "OK and KO trades in a row"),
	]
	if u == StatUnit.Euros and acc:
		more.insert(0, ("Return", f"{t.pcent:+.1f}% of {acc.account:,.0f}€", "the total over the account"))
	# the rest beside the counts, to use the width
	sep = QFrame()
	sep.setFrameShape(QFrame.Shape.VLine)
	sep.setFrameShadow(QFrame.Shadow.Sunken)
	g.addWidget(sep, 0, 5, max(len(rows) + 1, len(more)), 1)
	for r, (name, val, tip) in enumerate(more):
		cell(r, 6, name, True, align=Qt.AlignmentFlag.AlignLeft)
		lbl = QLabel(val)
		lbl.setToolTip(tip)
		g.addWidget(lbl, r, 7, Qt.AlignmentFlag.AlignLeft)
	return w

class TodayPanel(QWidget):
	"""the last day, week and month of trades, in euros, at a glance"""
	def __init__(self, rb):
		super(TodayPanel, self).__init__()
		self.rb = rb
		layout = QVBoxLayout(self)
		if self.rb is None:
			return
		trades = self.rb.listedtrades()	# those filtered, B/D/R toggles too
		self.trades = trades
		if not trades:
			layout.addWidget(QLabel("No trades"))
			layout.addStretch()
			return
		last = trades[-1].datein
		grid = QFrame()
		grid.setFrameShape(QFrame.Shape.StyledPanel)
		g = QGridLayout(grid)
		bold = QFont()
		bold.setBold(True)
		for c, h in enumerate(["", "trades", "OK", "KO", "win", "€"]):
			lbl = QLabel(h)
			lbl.setFont(bold)
			g.addWidget(lbl, 0, c, Qt.AlignmentFlag.AlignRight)
		day = f"{last:%a %d %b}" if last else "Day"
		for r, (name, flt) in enumerate(((day, Filter.thisday), ("Week", Filter.thisweek),
				("Month", Filter.thismonth)), 1):
			ts = flt(trades)
			t = StatTotals(self.rb.account, ts)
			won = 100 * t.nok / (t.nok + t.nko) if t.nok + t.nko else 0
			color = "darkgreen" if t.total > 0 else "darkred" if t.total < 0 else "black"
			vals = [name, f"{t.ntrades}", f"{t.nok}", f"{t.nko}", f"{won:.0f}%", f"{t.total:+,.0f}"]
			for c, v in enumerate(vals):
				lbl = QLabel(v)
				if c == 0:
					lbl.setFont(bold)
				if c == 5:
					lbl.setStyleSheet(f"color: {color}; font-weight: bold;")
				g.addWidget(lbl, r, c, Qt.AlignmentFlag.AlignLeft if c == 0 else Qt.AlignmentFlag.AlignRight)
		layout.addWidget(grid)
		# the day, trade by trade, and the week
		for title, flt in (("Day €", Filter.thisday), ("Week €", Filter.thisweek)):
			w = StatsWindow.plot(title, tradevaluetots(flt(trades), StatUnit.Euros))
			w.setFixedSize(300, 170)
			layout.addWidget(w)
		w = resultpie(Filter.thisday(trades), StatKind.Cnt, StatUnit.Euros)
		w.setFixedSize(300, 170)
		layout.addWidget(w)
		layout.addStretch()
