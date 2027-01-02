#
# drawings on top of an image: lines, arrows, circles, rectangles, text
# boxes, Fibonacci levels and trade positions, in
# image coordinates, with the undo commands that change them and their
# JSON form, kept in a file next to the image (see Journal.drawpath)
#
import base64
import json
import math
import os

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QLineF, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
	QBrush, QColor, QFont, QFontMetricsF, QImage, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QRegion, QUndoCommand,
	QUndoStack
)
from PySide6.QtWidgets import (
	QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsTextItem,
	QStyle
)

from util import look

DRAWVERSION = 1
DRAWEXT = ".drw"	# the files the drawings of an image are kept in, next to it
KINDS = ("line", "arrow", "circle", "rect", "text", "pencil", "fib", "trade", "image")
FLAGS = (QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
ZDRAW = 10

DASHES = {"solid": Qt.PenStyle.SolidLine, "dash": Qt.PenStyle.DashLine, "dot": Qt.PenStyle.DotLine}
LABELSIZE = 16	# the size of labels kept without one (old files)
DRAWCOLOR = "#000000"	# the color the tools start with
DRAWWIDTH = 2.0	# the line width the tools start with
TEXTSIZE = 14	# the text size they start with: text boxes, labels, fib levels
FILLALPHA = 64	# how opaque the fill of a rectangle or ellipse is, by default (0 to 255)
LABELSTYLE = "bold"	# the style (TEXTSTYLES) of a label kept without one: of a line, arrow, ellipse or rectangle
TEXTSTYLES = (("Normal", "normal"), ("Bold", "bold"), ("Slant", "slant"), ("Bold slant", "boldslant"))

def mkpen(color, width, dash="solid"):
	p = QPen(QColor(color), width)
	p.setCapStyle(Qt.PenCapStyle.RoundCap if dash != "dash" else Qt.PenCapStyle.FlatCap)
	p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
	p.setStyle(DASHES.get(dash, Qt.PenStyle.SolidLine))
	return p

def textfont(size, style):
	"""the font of text of size in pixels and style (TEXTSTYLES)"""
	f = QFont()
	f.setPixelSize(int(size))
	f.setBold("bold" in style)
	f.setItalic("slant" in style)
	return f

def labelfont(it):
	"""the font of the label of it"""
	return textfont(it.size, it.style)

def allprops(it):
	"""what setprops can change in it, to undo it"""
	return {k: getattr(it, k) for k in it.PROPS + ("color", "width")}

def fillcolor(it, color=None):
	"""the color that fills it: color, or its fill, as opaque as its alpha"""
	c = QColor(color or it.fill)
	c.setAlpha(int(it.alpha))
	return c

def setprops(it, d):
	"""set the PROPS of item it in d, and its color and width, if there"""
	it.prepareGeometryChange()
	for k in it.PROPS + ("color", "width"):
		if k in d:
			setattr(it, k, d[k])
	if hasattr(it, "setPen"):
		it.setPen(mkpen(it.color, it.width, getattr(it, "dash", "solid")))
	it.update()

def inscene(it, r, body):
	"""label rect r of item it, moved left or right to stay on the image
	(on a data chart, on its plot), while body, its drawing's own rect in
	item coordinates, is on it: a drawing off it takes its label with it"""
	sc = it.scene()
	if sc is None:
		return r
	fn = getattr(it, "plotfn", None)
	plot = fn() if fn is not None else None
	sr = it.mapRectFromScene(plot if plot is not None else sc.sceneRect())
	if body.right() < sr.left() or body.left() > sr.right():
		return r
	if r.right() > sr.right():
		r.moveRight(sr.right())
	if r.left() < sr.left():
		r.moveLeft(sr.left())
	return r

def tagfont():
	"""the font of the tags on the axes of a data chart"""
	f = QFont()
	f.setPixelSize(13)
	return f

def paintlabel(it, painter, r):
	painter.setFont(labelfont(it))
	painter.setPen(QColor(it.labelcolor or it.color))
	painter.drawText(r, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, it.label)

def clipout(painter, it, r):
	"""draw nothing under label rect r from now on, so lines don't cross it"""
	big = it.boundingRect().adjusted(-50, -50, 50, 50).toAlignedRect()
	painter.setClipRegion(QRegion(big).subtracted(QRegion(r.adjusted(-3, 0, 3, 0).toAlignedRect())),
		Qt.ClipOperation.IntersectClip)

def cliprect(it):
	"""on a data chart, where it is drawn, in the scene: the plot (its
	plotfn, set by the view), so a drawing moved off it doesn't cover the
	axes, but for the room right of the last candle (its roomfn) unless it
	goes on there (intoroom: it starts before it); None elsewhere"""
	fn = getattr(it, "plotfn", None)
	r = fn() if fn is not None else None
	if r is None:
		return None
	fn = getattr(it, "roomfn", None)
	room = fn() if fn is not None else None
	into = getattr(it, "intoroom", None)
	if room is not None and room < r.right() and not (into is not None and into(room)):
		r = QRectF(r.left(), r.top(), max(0.0, room - r.left()), r.height())
	return r

def clipplot(it, painter):
	"""draw nothing of it out of its cliprect"""
	r = cliprect(it)
	if r is not None:
		painter.setClipRect(it.mapRectFromScene(r), Qt.ClipOperation.IntersectClip)

def shownright(it, x):
	"""x, the right end of it in its coordinates, or the right of where it
	is drawn when that is left of x: where a label centered or aligned
	right ends, so it shows"""
	r = cliprect(it)
	if r is None:
		return x
	return min(x, it.mapFromScene(QPointF(r.right(), 0)).x())

def startsbefore(it, x, local):
	"""whether item it, from local x on (its coordinates), starts left of
	scene x"""
	return it.mapToScene(QPointF(local, 0)).x() < x

def inplot(paint):
	"""paint of a shape, clipped to the plot of a data chart (see clipplot)"""
	def clipped(self, painter, option, widget=None):
		painter.save()
		clipplot(self, painter)
		paint(self, painter, option, widget)
		painter.restore()
	return clipped

def labeldict(it, d):
	"""add the label of it, if any, and its line style to d"""
	if getattr(it, "dash", "solid") != "solid":
		d["dash"] = it.dash
	if it.label:
		d["label"], d["valign"], d["align"], d["size"] = it.label, it.valign, it.align, it.size
		if it.labelcolor:
			d["labelcolor"] = it.labelcolor
		if it.style != LABELSTYLE:
			d["style"] = it.style
	return d

# how a line extends to the edges: (name, value); "" is not extended
EXTENDS = (("No", ""), ("Before", "before"), ("After", "after"), ("Across", "across"))

def extendside(v):
	"""how a line extends, one of EXTENDS, from v as saved: True (older
	files and looks) is across"""
	if v is True:
		return "across"
	return v if v in [e for _, e in EXTENDS] else ""

class LineShape(QGraphicsLineItem):
	"""a line, with a head at its end when arrow, solid, dashed or dotted
	(dash), and a label above, across or below it (valign) at its left end,
	its middle or past its right end (align). A line (not an arrow) can
	extend (EXTENDS) before its points (left, or up for a vertical one),
	after them (right, or down) or across the image: a horizontal one to
	the left and right edges, a vertical one to the top and bottom, any
	other to where it meets them (on a data chart, the edges of its plot:
	plotfn), unless it stops before them (stops: points where it ends,
	one on each side at most, see stopat); then its label goes
	by the edges: at the left or right one (align) for a horizontal line,
	the top or bottom one (valign) for a vertical one; and with mark, its
	price or time is shown on the axis (axesfn, pricefn, as a position's).
	Double click calls edit(self)"""
	PROPS = ("dash", "label", "labelcolor", "valign", "align", "size", "style", "extend", "mark", "stops")

	def __init__(self, p1, p2, color, width, arrow=False, dash="solid", label="", labelcolor=None,
			valign="above", align="center", size=LABELSIZE, extend="", mark=False, style=LABELSTYLE, stops=()):
		super().__init__(QLineF(p1, p2))
		self.kind = "arrow" if arrow else "line"
		self.color = color
		self.width = width
		self.dash, self.label, self.labelcolor, self.valign, self.align, self.size = (
			dash, label, labelcolor, valign, align, size)
		self.style = style
		self.extend = extendside(extend)
		self.mark = bool(mark)
		self.stops = [QPointF(q) for q in stops]	# in its coordinates
		self.edit = None
		self.plotfn = None	# set by the view: () -> the plot of a data chart (scene), or None
		self.axesfn = None	# and () -> (x of the price axis, y of the time axis, the time at x as text), or None
		self.pricefn = None	# and (scene y) -> the price there, or None
		self.setPen(mkpen(color, width, dash))
		# extended, its ends depend on where it is on the image
		self.setFlags(FLAGS | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
		self.setZValue(ZDRAW)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.color, self.width = color, width
		self.setPen(mkpen(color, width, self.dash))

	def setprops(self, d):
		setprops(self, d)
		self.extend = extendside(self.extend)

	def itemChange(self, change, value):
		if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.extended():
			self.prepareGeometryChange()
		return super().itemChange(change, value)

	def extended(self):
		return self.extend and self.kind == "line" and self.scene() is not None

	def intoroom(self, x):
		"""whether it goes on into the room past the last candle, at scene
		x: when it starts before it"""
		l = self.line()
		return startsbefore(self, x, min(l.x1(), l.x2()))

	def vertical(self):
		l = self.line()
		return abs(l.dx()) < abs(l.dy())

	def area(self):
		"""where it goes extended, in its coordinates: the plot of a data
		chart, else the image"""
		r = self.plotfn() if self.plotfn is not None else None
		return self.mapRectFromScene(r if r is not None else self.scene().sceneRect())

	def endlabel(self):
		"""whether its label goes by an edge, extended: the left or right
		one (align) for a horizontal line, the top or bottom one (valign)
		for a vertical line"""
		if not self.extended() or not self.label:
			return False
		return self.valign in ("above", "below") if self.vertical() else self.align in ("left", "right")

	def drawn(self):
		"""the line as drawn: extended to the edges of the image (or plot)
		before its points, after them or across, if so"""
		if not self.extended():
			return self.line()
		l = self.line()
		span = self.span(self.area())
		if span is None:
			return l
		lo, hi = span	# as l.p1() + t (l.p2() - l.p1()): its points are at 0 and 1
		key = (lambda p: p.y()) if self.vertical() else (lambda p: p.x())
		p1first = key(l.p1()) <= key(l.p2())
		if self.extend != "across" and (self.extend == "before") == p1first:
			hi = min(hi, 1)
		elif self.extend != "across":
			lo = max(lo, 0)
		for q in self.stops:
			t = self.at(q)
			if t > 1:
				hi = min(hi, t)
			elif t < 0:
				lo = max(lo, t)
		return QLineF(l.pointAt(lo), l.pointAt(max(lo, hi)))

	def at(self, q):
		"""where point q (in its coordinates) falls along it, as in span"""
		l = self.line()
		d = l.p2() - l.p1()
		n = QPointF.dotProduct(d, d)
		return QPointF.dotProduct(q - l.p1(), d) / n if n > 1e-12 else 0.0

	def stopat(self, p):
		"""its stops with one at scene point p, on its extension past its
		points, replacing the one on that side; None when p is between its
		points or it is not extended"""
		q = self.mapFromScene(p)
		t = self.at(q)
		if not self.extended() or 0 <= t <= 1:
			return None
		on = self.line().pointAt(t)
		return [s for s in self.stops if (self.at(s) > 1) != (t > 1)] + [on]

	def clipped(self, r):
		"""the line through its two points, between the sides of rectangle r"""
		l = self.line()
		span = self.span(r)
		return l if span is None else QLineF(l.pointAt(span[0]), l.pointAt(span[1]))

	def span(self, r):
		"""where the line through its two points is inside rectangle r, as
		(lo, hi) of l.p1() + t (l.p2() - l.p1()), l its line; None when
		it is not, or too short"""
		l = self.line()
		if l.length() < 1e-6:
			return None
		lo, hi = -math.inf, math.inf
		for a, d, mn, mx in ((l.x1(), l.dx(), r.left(), r.right()), (l.y1(), l.dy(), r.top(), r.bottom())):
			if abs(d) < 1e-9:
				if not mn <= a <= mx:
					return None
				continue
			t1, t2 = sorted(((mn - a) / d, (mx - a) / d))
			lo, hi = max(lo, t1), min(hi, t2)
		return None if lo > hi else (lo, hi)

	def head(self):
		l = self.line()
		if self.kind != "arrow" or l.length() < 1:
			return None
		size = max(16.0, self.width * 5)
		a = math.atan2(l.dy(), l.dx())
		p = l.p2()
		left = p - QPointF(math.cos(a - math.pi / 7) * size, math.sin(a - math.pi / 7) * size)
		right = p - QPointF(math.cos(a + math.pi / 7) * size, math.sin(a + math.pi / 7) * size)
		return QPolygonF([p, left, right])

	def labelrect(self):
		"""where the label goes, or None"""
		if not self.label:
			return None
		if self.endlabel():
			return self.endlabelrect()
		l = self.line()
		a, b = sorted((l.p1(), l.p2()), key=lambda p: (p.x(), p.y()))
		fm = QFontMetricsF(labelfont(self))
		w, h = fm.horizontalAdvance(self.label) + 4, fm.height()
		gap = self.width / 2 + 3
		end = shownright(self, b.x())
		if self.align != "left" and a.x() < end < b.x():	# cut: it ends where it is drawn
			b = l.pointAt((end - l.x1()) / l.dx())
		if self.align == "left":
			x, y = a.x(), a.y()
		elif self.align == "right":
			x, y = b.x() + gap + (6 if self.head() is not None and l.p2() == b else 0), b.y()
		else:
			x, y = (a.x() + b.x()) / 2 - w / 2, (a.y() + b.y()) / 2
		top = {"above": y - gap - h, "below": y + gap}.get(self.valign, y - h / 2)
		return inscene(self, QRectF(x, top, w, h), QRectF(a, b).normalized())

	def endlabelrect(self):
		"""the label by an edge of the line extended (see endlabel): a
		vertical one's left of it, right of it or across it (align), a
		horizontal one's above, below or across it (valign)"""
		fm = QFontMetricsF(labelfont(self))
		w, h = fm.horizontalAdvance(self.label) + 4, fm.height()
		l = self.drawn()
		a, b = sorted((l.p1(), l.p2()), key=(lambda p: p.y()) if self.vertical() else (lambda p: p.x()))
		gap, edge = self.width / 2 + 3, 3
		if self.vertical():
			e = a if self.valign == "above" else b
			y = e.y() + edge if self.valign == "above" else e.y() - edge - h
			x = {"left": e.x() - gap - w, "right": e.x() + gap}.get(self.align, e.x() - w / 2)
		else:
			e = a if self.align == "left" else b
			x = e.x() + edge if self.align == "left" else e.x() - edge - w
			y = {"above": e.y() - gap - h, "below": e.y() + gap}.get(self.valign, e.y() - h / 2)
		return inscene(self, QRectF(x, y, w, h), QRectF(l.p1(), l.p2()).normalized())

	def axistag(self):
		"""(rect, text) in scene coordinates of its price on the price axis,
		extended across, or its time on the time axis, extended up and
		down, when marked on a data chart; else None"""
		ax = self.axesfn() if self.axesfn is not None and self.mark and self.extended() else None
		if ax is None:
			return None
		px, ty, timeat = ax
		l = QLineF(self.mapToScene(self.line().p1()), self.mapToScene(self.line().p2()))
		fm = QFontMetricsF(tagfont())
		h = fm.height() + 4
		if abs(l.dy()) < 0.5 and self.pricefn is not None:
			price = self.pricefn(l.y1())
			if price is None:
				return None
			text = f"{price:.2f}"
			return QRectF(px + 1, l.y1() - h / 2, fm.horizontalAdvance(text) + 10, h), text
		if abs(l.dx()) < 0.5:
			text = timeat(l.x1())
			if not text:
				return None
			w = fm.horizontalAdvance(text) + 10
			return QRectF(l.x1() - w / 2, ty + 1, w, h), text
		return None

	def boundingRect(self):
		d = self.drawn()
		r = super().boundingRect().united(QRectF(d.p1(), d.p2()).normalized())
		tag = self.axistag()
		if tag is not None:
			r = r.united(self.mapRectFromScene(tag[0]))
		h = self.head()
		if h is not None:
			r = r.united(h.boundingRect())
		m = self.width * 2 + 2
		r = r.adjusted(-m, -m, m, m)
		lr = self.labelrect()
		return r.united(lr.adjusted(-4, -2, 4, 2)) if lr is not None else r

	def shape(self):
		path = QPainterPath()
		l = self.drawn()
		path.moveTo(l.p1())
		path.lineTo(l.p2())
		s = QPainterPathStroker()
		s.setWidth(max(self.width, 1) + 8)	# easier to pick
		path = s.createStroke(path)
		h = self.head()
		if h is not None:
			path.addPolygon(h)
		lr = self.labelrect()
		if lr is not None:
			path.addRect(lr)
		return path

	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		painter.save()
		clipplot(self, painter)
		lr = self.labelrect()
		if lr is not None:
			paintlabel(self, painter, lr)
			clipout(painter, self, lr)
		painter.setPen(mkpen(self.color, self.width, self.dash))
		l = self.line()
		h = self.head()
		if h is not None:
			# stop the line at the base of the head, so its end stays sharp
			base = (h[1] + h[2]) / 2
			painter.drawLine(l.p1(), base)
			painter.setBrush(QBrush(QColor(self.color)))
			painter.setPen(mkpen(self.color, 1))
			painter.drawPolygon(h)
		else:
			painter.drawLine(self.drawn())
		painter.restore()
		tag = self.axistag()
		if tag is not None:	# its price or time on the axis
			r = self.mapRectFromScene(tag[0])
			painter.fillRect(r, QColor(self.color))
			painter.setFont(tagfont())
			painter.setPen(QColor("white"))
			painter.drawText(r, Qt.AlignmentFlag.AlignCenter, tag[1])
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.setBrush(Qt.BrushStyle.NoBrush)
			painter.drawPath(self.shape())

	def mouseDoubleClickEvent(self, ev):
		if self.edit is not None:
			self.edit(self)
			return
		super().mouseDoubleClickEvent(ev)

	def todict(self):
		l = self.line()
		p1, p2 = self.mapToScene(l.p1()), self.mapToScene(l.p2())
		d = labeldict(self, {"kind": self.kind, "p1": pt(p1), "p2": pt(p2), "color": self.color, "width": self.width})
		if self.extend and self.kind == "line":
			d["extend"] = self.extend
		if self.mark and self.kind == "line":
			d["mark"] = True
		if self.stops and self.kind == "line":
			d["stops"] = [pt(self.mapToScene(q)) for q in self.stops]
		return d

	def setend(self, p):
		self.prepareGeometryChange()
		self.setLine(QLineF(self.line().p1(), self.mapFromScene(p)))

	def small(self):
		return self.line().length() < 4

	# its ends can be dragged when it is selected (see handles)
	def handles(self):
		l = self.line()
		return [self.mapToScene(l.p1()), self.mapToScene(l.p2())]

	def geom(self):
		return QLineF(self.line())

	def setgeom(self, g):
		self.prepareGeometryChange()
		self.setLine(QLineF(g))

	def movehandle(self, i, p, start, straight=False):
		"""move end i to scene point p; straight keeps it level or plumb with the other"""
		q = self.mapFromScene(p)
		o = start.p2() if i == 0 else start.p1()
		if straight:
			if abs(q.x() - o.x()) >= abs(q.y() - o.y()):
				q.setY(o.y())
			else:
				q.setX(o.x())
		self.setgeom(QLineF(q, o) if i == 0 else QLineF(o, q))

class CircleShape(QGraphicsEllipseItem):
	"""an ellipse (a circle when both radii are the same), solid, dashed
	or dotted (dash), optionally filled (fill color and alpha, 0 to 255,
	for the fill alone), with a label above, across or below it (valign),
	at its left, middle or right (align). Double click calls edit(self)"""
	PROPS = ("fill", "alpha", "dash", "label", "labelcolor", "valign", "align", "size", "style")

	def __init__(self, rect, color, width, dash="solid", label="", labelcolor=None, valign="above",
			align="center", size=LABELSIZE, style=LABELSTYLE, fill=None, alpha=FILLALPHA):
		super().__init__(rect)
		self.kind = "circle"
		self.color = color
		self.width = width
		self.fill, self.alpha = fill, alpha
		self.dash, self.label, self.labelcolor, self.valign, self.align, self.size = (
			dash, label, labelcolor, valign, align, size)
		self.style = style
		self.origin = rect.center()	# while drawing: its center
		self.edit = None
		self.setPen(mkpen(color, width, dash))
		self.setFlags(FLAGS)
		self.setZValue(ZDRAW)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.color, self.width = color, width
		self.setPen(mkpen(color, width, self.dash))

	def setprops(self, d):
		setprops(self, d)

	def labelrect(self):
		if not self.label:
			return None
		r = self.rect()
		r.setRight(max(r.left(), shownright(self, r.right())))
		fm = QFontMetricsF(labelfont(self))
		w, h = fm.horizontalAdvance(self.label) + 4, fm.height()
		gap = self.width / 2 + 3
		x = {"left": r.left(), "right": r.right() - w}.get(self.align, r.center().x() - w / 2)
		top = {"above": r.top() - gap - h, "below": r.bottom() + gap}.get(self.valign, r.center().y() - h / 2)
		return inscene(self, QRectF(x, top, w, h), r)

	def boundingRect(self):
		m = self.width * 2 + 2
		r = self.rect().adjusted(-m, -m, m, m)
		lr = self.labelrect()
		return r.united(lr.adjusted(-4, -2, 4, 2)) if lr is not None else r

	def shape(self):
		# its outline, so the inside doesn't hide what is under it, unless filled
		path = QPainterPath()
		path.addEllipse(self.rect())
		if self.fill:
			path.addPath(self.labelpath())
			return path
		s = QPainterPathStroker()
		s.setWidth(max(self.width, 1) + 8)
		path = s.createStroke(path)
		path.addPath(self.labelpath())
		return path

	def labelpath(self):
		path = QPainterPath()
		lr = self.labelrect()
		if lr is not None:
			path.addRect(lr)
		return path

	@inplot
	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		painter.save()
		clipplot(self, painter)
		lr = self.labelrect()
		if lr is not None:
			paintlabel(self, painter, lr)
			clipout(painter, self, lr)
		painter.setPen(mkpen(self.color, self.width, self.dash))
		painter.setBrush(fillcolor(self) if self.fill else Qt.BrushStyle.NoBrush)
		painter.drawEllipse(self.rect())
		if lr is not None:
			painter.restore()
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.drawRect(self.rect())

	def mouseDoubleClickEvent(self, ev):
		if self.edit is not None:
			self.edit(self)
			return
		super().mouseDoubleClickEvent(ev)

	def todict(self):
		d = {"kind": "circle", "rect": rct(self.mapRectToScene(self.rect())), "color": self.color, "width": self.width}
		if self.fill:
			d["fill"], d["alpha"] = self.fill, self.alpha
		return labeldict(self, d)

	def setend(self, p, round_=False):
		"""while drawing: the ellipse centered at origin that goes through
		scene point p; a circle when round_"""
		self.prepareGeometryChange()
		c = self.origin
		d = self.mapFromScene(p) - c
		if round_:
			rx = ry = math.hypot(d.x(), d.y())
		else:	# p at 45 degrees of it: (dx/rx)^2 + (dy/ry)^2 = 1
			rx, ry = abs(d.x()) * math.sqrt(2), abs(d.y()) * math.sqrt(2)
		self.setRect(QRectF(c.x() - rx, c.y() - ry, 2 * rx, 2 * ry))

	def small(self):
		r = self.rect()
		return r.width() < 4 and r.height() < 4

	# its center and the ends of its two radii, the one to the right and
	# the one up, can be dragged when it is selected (see handles)
	def handles(self):
		r = self.rect()
		c = r.center()
		return [self.mapToScene(c), self.mapToScene(QPointF(r.right(), c.y())),
			self.mapToScene(QPointF(c.x(), r.top()))]

	def geom(self):
		return QRectF(self.rect())

	def setgeom(self, g):
		self.prepareGeometryChange()
		self.setRect(QRectF(g))
		self.origin = g.center()

	def movehandle(self, i, p, start, straight=False):
		"""move handle i to scene point p: the center (0) moves it all; the
		end of a radius (1, across; 2, up) changes that radius, and both of
		them, as a circle, when straight"""
		q = self.mapFromScene(p)
		c = start.center()
		rx, ry = start.width() / 2, start.height() / 2
		if i == 0:
			c = q
		elif i == 1:
			rx = abs(q.x() - c.x())
			ry = rx if straight else ry
		else:
			ry = abs(q.y() - c.y())
			rx = ry if straight else rx
		self.setgeom(QRectF(c.x() - rx, c.y() - ry, 2 * rx, 2 * ry))

# the text boxes in the menu of the Text tool: their color, style, frame
# and background (size only when it is not the bar's)
TEXTSETS = {
	"note": {"color": "#000000", "style": "normal", "border": True, "bg": "#ffffff"},
	"plain": {"color": "#000000", "style": "normal", "border": False, "bg": ""},
	"bigblue": {"color": "#1e63d6", "style": "normal", "border": True, "bg": "#ffffff", "size": 18},
}

# the rectangles in the menu of the Rect tool: their border, fill, middle line and label
RECTSETS = {
	"BRK": {"color": "#33af58", "width": 2.0, "fill": "#33af58", "alpha": 20, "middle": True, "midcolor": None,
		"label": "BRK", "align": "center", "labelcolor": "#000000",
		"size": 14, "style": "bold"},
	"MB": {"color": "#33af58", "width": 2.0, "fill": "#33af58", "alpha": 20, "middle": True, "midcolor": None,
		"label": "MB", "align": "center", "labelcolor": "#000000",
		"size": 14, "style": "bold"},
	"FVG": {"color": "#000000", "width": 1.0, "fill": "#ff9800", "alpha": 40, "middle": True, "midcolor": None,
		"label": "FVG", "align": "center", "labelcolor": "#000000",
		"size": 14, "style": "bold"},
	"IFVG+": {"color": "#ef4f1b", "width": 2.0, "fill": "#ff9800", "alpha": 60, "middle": True, "midcolor": "#ff5061",
		"label": "IFVG+", "align": "center", "labelcolor": "#000000",
		"size": 14, "style": "bold"},
	"IFVG-": {"color": "#549df2", "width": 2.0, "fill": "#00bcd4", "alpha": 54, "middle": True, "midcolor": "#000000",
		"label": "IFVG-", "align": "center", "labelcolor": "#000000",
		"size": 14, "style": "bold"},
}

class RectShape(QGraphicsRectItem):
	"""a rectangle: its border, and optionally a fill (fill color and alpha,
	0 to 255), a dashed line across its middle (midcolor, or the border's),
	and a label in its middle, aligned left, center or right (labelcolor, or
	the border's), of size. The border is solid, dashed or dotted (dash).
	Double click calls edit(self)"""
	PROPS = ("fill", "alpha", "middle", "midcolor", "label", "align", "labelcolor", "dash", "size", "style")

	def __init__(self, rect, color, width, fill=None, alpha=FILLALPHA, middle=False, label="", align="center",
			midcolor=None, labelcolor=None, dash="solid", size=LABELSIZE, style=LABELSTYLE):
		super().__init__(rect)
		self.kind = "rect"
		self.color = color
		self.width = width
		self.fill, self.alpha, self.middle, self.label, self.align = fill, alpha, middle, label, align
		self.midcolor, self.labelcolor = midcolor, labelcolor
		self.dash, self.size, self.style = dash, size, style
		self.origin = rect.topLeft()
		self.edit = None
		self.setFlags(FLAGS)
		self.setZValue(ZDRAW)

	def props(self):
		return {k: getattr(self, k) for k in self.PROPS}

	def setprops(self, d):
		setprops(self, d)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.color, self.width = color, width
		self.update()

	def font(self):
		return labelfont(self)

	def intoroom(self, x):
		"""whether it goes on into the room past the last candle, at scene
		x: when it starts before it"""
		return startsbefore(self, x, self.rect().left())

	def labelrect(self):
		"""where the label goes: across the middle of the rectangle, as
		far as it is drawn"""
		r = self.rect()
		r.setRight(max(r.left(), shownright(self, r.right())))
		h = self.size * 1.4
		m = self.width / 2 + 3
		return QRectF(r.left() + m, r.center().y() - h / 2, max(r.width() - 2 * m, 1), h)

	def labelspan(self):
		"""the left and right x of the label's text, and where it starts"""
		lr = self.labelrect()
		w = QFontMetricsF(self.font()).horizontalAdvance(self.label)
		if self.align == "left":
			x = lr.left()
		elif self.align == "right":
			x = lr.right() - w
		else:
			x = lr.center().x() - w / 2
		return x, x + w

	def boundingRect(self):
		m = self.width * 2 + 2
		r = self.rect().adjusted(-m, -m, m, m)
		if self.label:
			lr = self.labelrect()
			extra = max(0.0, QFontMetricsF(self.font()).horizontalAdvance(self.label) - lr.width()) + 2
			r = r.united(lr.adjusted(-extra, 0, extra, 0))
		return r

	def shape(self):
		# its border, so the inside doesn't hide what is under it, unless filled
		path = QPainterPath()
		path.addRect(self.rect())
		if self.fill:
			return path
		s = QPainterPathStroker()
		s.setWidth(max(self.width, 1) + 8)
		return s.createStroke(path)

	@inplot
	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		r = self.rect()
		if self.fill:
			painter.fillRect(r, fillcolor(self))
		painter.setPen(mkpen(self.color, self.width, self.dash))
		painter.setBrush(Qt.BrushStyle.NoBrush)
		painter.drawRect(r)
		if self.middle:
			pen = mkpen(self.midcolor or self.color, max(1.0, self.width / 2))
			pen.setStyle(Qt.PenStyle.DashLine)
			painter.setPen(pen)
			y = r.center().y()
			if self.label:	# not across the label
				a, b = self.labelspan()
				gap = self.size / 2
				if a - gap > r.left():
					painter.drawLine(QPointF(r.left(), y), QPointF(a - gap, y))
				if b + gap < r.right():
					painter.drawLine(QPointF(b + gap, y), QPointF(r.right(), y))
			else:
				painter.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
		if self.label:
			painter.setFont(self.font())
			painter.setPen(QColor(self.labelcolor or self.color))
			al = {"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight}.get(
				self.align, Qt.AlignmentFlag.AlignHCenter)
			# a label wider than the rectangle goes out of it, by the side it's aligned to
			painter.drawText(self.labelrect(), al | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip, self.label)
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.drawRect(r.adjusted(-3, -3, 3, 3))

	def mouseDoubleClickEvent(self, ev):
		if self.edit is not None:
			self.edit(self)
			return
		super().mouseDoubleClickEvent(ev)

	def todict(self):
		d = {"kind": "rect", "rect": rct(self.mapRectToScene(self.rect())), "color": self.color, "width": self.width}
		if self.fill:
			d["fill"], d["alpha"] = self.fill, self.alpha
		if self.middle:
			d["middle"] = True
			if self.midcolor:
				d["midcolor"] = self.midcolor
		if self.label:
			d["label"], d["align"] = self.label, self.align
			if self.labelcolor:
				d["labelcolor"] = self.labelcolor
			if self.size != LABELSIZE:
				d["size"] = self.size
			if self.style != LABELSTYLE:
				d["style"] = self.style
		if self.dash != "solid":
			d["dash"] = self.dash
		return d

	def setend(self, p):
		self.prepareGeometryChange()
		self.setRect(QRectF(self.origin, self.mapFromScene(p)).normalized())

	def small(self):
		r = self.rect()
		return r.width() < 4 and r.height() < 4

	# its corners, and the middle of its sides, can be dragged when it is
	# selected (see handles)
	def handles(self):
		return [self.mapToScene(c) for c in corners(self.rect()) + sides(self.rect())]

	def geom(self):
		return QRectF(self.rect())

	def setgeom(self, g):
		self.prepareGeometryChange()
		self.setRect(QRectF(g))
		self.origin = g.topLeft()

	def movehandle(self, i, p, start, straight=False):
		"""move corner i (0 to 3) to scene point p, the opposite one staying
		put; straight moves it only across or only up and down, as the mouse
		goes most. Handles 4 to 7 move just the left, right, top or bottom side."""
		self.setgeom(reshaped(start, i, self.mapFromScene(p), straight))

def pngtext(img):
	"""image img (a QImage) as the text of a PNG (base64), to keep in a drawing"""
	buf = QBuffer()
	buf.open(QIODevice.OpenModeFlag.WriteOnly)
	img.save(buf, "PNG")
	return base64.b64encode(bytes(buf.data())).decode("ascii")

def pngimage(text):
	"""the QImage of the text of a PNG made by pngtext (null if it isn't one)"""
	img = QImage()
	img.loadFromData(QByteArray(base64.b64decode(text)), "PNG")
	return img

IMAGEMIN = 8	# the width an image pasted keeps at least

class ImageShape(RectShape):
	"""an image pasted on the picture, in rectangle rect: moved as a
	rectangle is, made larger or smaller by its corners keeping its
	aspect; kept in the
	drawing as the text of its PNG (see pngtext), so it goes wherever
	the drawing goes"""
	PROPS = ()

	def __init__(self, rect, img):
		super().__init__(rect, "#000000", 0)
		self.kind = "image"
		self.img = img

	def boundingRect(self):
		return self.rect().adjusted(-4, -4, 4, 4)

	def shape(self):
		path = QPainterPath()
		path.addRect(self.rect())
		return path

	def intoroom(self, x):
		return False

	@inplot
	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.SmoothPixmapTransform)
		painter.drawImage(self.rect(), self.img)
		if self.isSelected():
			selpen(painter, None)
			painter.setBrush(Qt.BrushStyle.NoBrush)
			painter.drawRect(self.rect().adjusted(-3, -3, 3, 3))

	# only its corners can be dragged, keeping its aspect (see handles)
	def handles(self):
		return [self.mapToScene(c) for c in corners(self.rect())]

	def movehandle(self, i, p, start, straight=False):
		"""move corner i (0 to 3) towards scene point p, the opposite one
		staying put, as wide as p says and as high as its aspect wants"""
		fixed = corners(start)[(i + 2) % 4]
		q = self.mapFromScene(p)
		aspect = self.img.width() / max(self.img.height(), 1)
		w = max(abs(q.x() - fixed.x()), IMAGEMIN)
		h = w / aspect
		x = fixed.x() - w if q.x() < fixed.x() else fixed.x()
		y = fixed.y() - h if q.y() < fixed.y() else fixed.y()
		self.setgeom(QRectF(x, y, w, h))

	def todict(self):
		return {"kind": "image", "rect": rct(self.mapRectToScene(self.rect())), "png": pngtext(self.img)}

class PencilShape(QGraphicsPathItem):
	"""a free hand stroke"""
	MINSTEP = 1.5	# image pixels between the points kept
	PROPS = ("dash",)

	def __init__(self, points, color, width, dash="solid"):
		super().__init__()
		self.kind = "pencil"
		self.color = color
		self.width = width
		self.dash = dash
		self.points = [QPointF(p) for p in points]
		self.setPen(mkpen(color, width, dash))
		self.setFlags(FLAGS)
		self.setZValue(ZDRAW)
		self.rebuild()

	def rebuild(self):
		path = QPainterPath()
		if self.points:
			path.moveTo(self.points[0])
			if len(self.points) == 1:
				path.lineTo(self.points[0])
			# smooth: quadratic curves through the midpoints
			for a, b in zip(self.points[1:], self.points[2:]):
				path.quadTo(a, (a + b) / 2)
			if len(self.points) > 1:
				path.lineTo(self.points[-1])
		self.setPath(path)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.color, self.width = color, width
		self.setPen(mkpen(color, width, self.dash))

	def setprops(self, d):
		setprops(self, d)

	def shape(self):
		s = QPainterPathStroker()
		s.setWidth(max(self.width, 1) + 8)
		s.setCapStyle(Qt.PenCapStyle.RoundCap)
		return s.createStroke(self.path())

	@inplot
	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		painter.setPen(self.pen())
		painter.setBrush(Qt.BrushStyle.NoBrush)
		painter.drawPath(self.path())
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.drawRect(self.path().boundingRect())

	def setend(self, p):
		p = self.mapFromScene(p)
		if self.points and QLineF(self.points[-1], p).length() < self.MINSTEP:
			return
		self.points.append(p)
		self.rebuild()

	def todict(self):
		d = {"kind": "pencil", "points": [pt(self.mapToScene(p)) for p in self.points],
			"color": self.color, "width": self.width}
		if self.dash != "solid":
			d["dash"] = self.dash
		return d

	def small(self):
		r = self.path().boundingRect()
		return r.width() < 3 and r.height() < 3

# the level sets for Fibonacci drawings: 0 is at the second point, 1 at the first
FIBSETS = {
	"OTE": (0.5, 0.62, 0.705, 0.79),
	"Quadrants": (0, 0.25, 0.5, 0.75, 1),
	"PO3": (-2.5, -2, -1.5, -1, -0.5, 0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 3.5),
}
FIBALL = tuple(sorted({l for ls in FIBSETS.values() for l in ls}))	# where Custom starts
FIBROWS = 20	# the levels in the custom form

def parselevels(text):
	"""the levels in text, numbers separated by spaces or commas, sorted;
	ValueError if one is not a number or there are none"""
	ls = sorted({float(x) for x in text.replace(",", " ").split()})
	if not ls:
		raise ValueError("no levels")
	return ls

def fmtlevels(levels):
	return " ".join(f"{l:g}" for l in levels)

class FibShape(QGraphicsItem):
	"""Fibonacci levels between p1 (level 1) and p2 (level 0): a horizontal
	line for each level, from the left point to right, or to the right
	edge of the image when extend, with its level past the right end (the
	lines end before the edge of the image so it fits), of size, or before
	the left end when labelat is "left"; extended, the lines stop
	short of the edge at the x of stops, when it has one (see stopat). The lines
	are solid, dashed or dotted (dash). The diagonal from p1 to p2 is drawn
	only when diagonal. With from2 the lines start at the x of p2 instead
	of the leftmost point, once drawn. While it is being drawn (live) a
	dashed line shows where the second point is. Its label, when it has
	one, goes after each level at the right, or before it at the left.
	The texts of the levels in the middle that would overlap others are
	not drawn (see shownys)."""
	SIZE = 14
	STYLE = "normal"	# its levels' style (TEXTSTYLES) when kept without one
	PROPS = ("dash", "size", "style", "labelat", "stops", "label")
	LOOK = ("width", "dash", "color", "size", "labelat", "style", "label")	# what its form and its sets keep of its look, after its levels

	def __init__(self, p1, p2, levels, color, width, right=None, extend=False, diagonal=False, dash="solid",
			size=SIZE, from2=False, labelat="right", style=STYLE, stops=(), label=""):
		super().__init__()
		self.kind = "fib"
		self.p1, self.p2 = QPointF(p1), QPointF(p2)
		self.levels = list(levels)
		self.color = color
		self.width = width
		self.right = max(p1.x(), p2.x()) if right is None else right
		self.extend = extend
		self.diagonal = diagonal
		self.from2 = from2
		self.dash, self.size, self.style = dash, size, style
		self.labelat = "left" if labelat == "left" else "right"
		self.stops = [QPointF(q) for q in stops]	# in its coordinates
		self.label = label
		self.live = False
		self.edit = None	# called with it on a double click, to change its levels
		self.setFlags(FLAGS)
		self.setZValue(ZDRAW)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.color, self.width = color, width
		self.update()

	def setlevels(self, levels, diagonal=None, from2=None):
		self.prepareGeometryChange()
		self.levels = list(levels)
		if diagonal is not None:
			self.diagonal = diagonal
		if from2 is not None:
			self.from2 = from2
		self.update()

	def start(self, p1=None, p2=None):
		"""the x where the lines start: that of p2 with from2, else that of
		the leftmost point. While it is being drawn they start at the
		leftmost point anyway, to see the levels."""
		p1, p2 = p1 or self.p1, p2 or self.p2
		return p2.x() if self.from2 and not self.live else min(p1.x(), p2.x())

	def setprops(self, d):
		setprops(self, d)

	def intoroom(self, x):
		"""whether it goes on into the room past the last candle, at scene
		x: when its first two points are left of it"""
		return all(startsbefore(self, x, p.x()) for p in (self.p1, self.p2))

	def leveltext(self, l):
		"""the text of level l: the level, and its label after it at the
		right, or before it at the left"""
		if not self.label:
			return f"{l:g}"
		if self.labelat == "left":
			return f"{self.label} {l:g}"
		return f"{l:g} {self.label}"

	def labelwidth(self):
		fm = QFontMetricsF(self.font())
		return max((fm.horizontalAdvance(self.leveltext(l)) for l in self.levels), default=0) + 8

	def font(self):
		return textfont(self.size, self.style)

	def setlive(self, on):
		self.prepareGeometryChange()	# with from2 the lines start elsewhere
		self.live = on
		self.update()

	def mouseDoubleClickEvent(self, ev):
		if self.edit is not None:
			self.edit(self)
			return
		super().mouseDoubleClickEvent(ev)

	def setend(self, p):
		"""move the second point; the lines end there for now"""
		self.prepareGeometryChange()
		self.p2 = self.mapFromScene(p)
		self.right = max(self.p1.x(), self.p2.x())

	def setright(self, x, extend=False):
		"""where the lines end, in scene x; never left of both points"""
		self.prepareGeometryChange()
		self.right = max(self.mapFromScene(QPointF(x, 0)).x(), self.start() + 1)
		self.extend = extend

	def xs(self):
		"""the left and right ends of the lines, leaving room for the levels
		before the right edge of the image when they go at the right (on
		a data chart, of where it is drawn: cliprect)"""
		left = self.start()
		right = self.right
		if self.scene() is not None:
			r = cliprect(self)
			edge = self.mapFromScene(QPointF((r or self.scene().sceneRect()).right(), 0)).x()
			if self.labelat == "right":
				edge -= self.labelwidth()
			if self.extend and self.stops:
				edge = min(edge, self.stops[0].x())
			right = edge if self.extend else min(right, edge)
		return left, max(right, left + 1)

	def stopat(self, p):
		"""its stops with the one at scene point p, past its points; None
		when p is not or it is not extended"""
		q = self.mapFromScene(p)
		if not self.extend or q.x() <= max(self.p1.x(), self.p2.x()):
			return None
		return [QPointF(q.x(), self.p2.y())]

	def labelrect(self, left, right, y, h):
		"""where the level of the line at y goes: past its right end, or
		before its left one"""
		w = self.labelwidth()
		if self.labelat == "left":
			return QRectF(left - 4 - w, y - h / 2, w, h)
		return QRectF(right + 4, y - h / 2, w, h)

	def ys(self):
		"""(level, y) of each line"""
		y1, y0 = self.p1.y(), self.p2.y()
		return [(l, y0 + (y1 - y0) * l) for l in self.levels]

	def shownys(self, h):
		"""the (level, y) of ys whose texts, h high, are drawn: the top
		and bottom ones always; from the top down, one in the middle
		only if it is clear of the one kept above it and of the bottom
		one"""
		ys = sorted(self.ys(), key=lambda t: t[1])
		if len(ys) < 3:
			return ys
		kept = [ys[0]]
		for t in ys[1:-1]:
			if t[1] - kept[-1][1] >= h and ys[-1][1] - t[1] >= h:
				kept.append(t)
		return kept + [ys[-1]]

	def boundingRect(self):
		left, right = self.xs()
		ys = [y for _, y in self.ys()] + [self.p1.y(), self.p2.y()]
		m = self.width * 2 + 4
		lw = self.labelwidth()
		return QRectF(QPointF(left - m - (lw if self.labelat == "left" else 0), min(ys) - self.size - m),
			QPointF(right + (lw if self.labelat == "right" else 0) + m, max(ys) + self.size + m))

	def shape(self):
		left, right = self.xs()
		path = QPainterPath()
		for _, y in self.ys():
			path.moveTo(left, y)
			path.lineTo(right, y)
		if self.diagonal:
			path.moveTo(self.p1)
			path.lineTo(self.p2)
		s = QPainterPathStroker()
		s.setWidth(max(self.width, 1) + 8)
		return s.createStroke(path)

	@inplot
	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		left, right = self.xs()
		dash = mkpen(self.color, 1)
		dash.setStyle(Qt.PenStyle.DashLine)
		painter.setPen(dash)
		if self.diagonal:
			painter.drawLine(self.p1, self.p2)
		if self.live:
			painter.drawLine(QPointF(left, self.p2.y()), QPointF(right, self.p2.y()))
		f = self.font()
		painter.setFont(f)
		h = QFontMetricsF(f).height()
		pen = mkpen(self.color, self.width, self.dash)
		pen.setCapStyle(Qt.PenCapStyle.FlatCap)
		painter.setPen(pen)
		for _, y in self.ys():
			painter.drawLine(QPointF(left, y), QPointF(right, y))
		painter.setPen(QColor(self.color))
		side = Qt.AlignmentFlag.AlignRight if self.labelat == "left" else Qt.AlignmentFlag.AlignLeft
		for l, y in self.shownys(h):
			painter.drawText(self.labelrect(left, right, y, h),
				side | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip, self.leveltext(l))
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.setBrush(Qt.BrushStyle.NoBrush)
			painter.drawRect(self.boundingRect())

	def todict(self):
		right = self.mapToScene(QPointF(self.right, 0)).x()
		d = {"kind": "fib", "p1": pt(self.mapToScene(self.p1)), "p2": pt(self.mapToScene(self.p2)),
			"right": round(right, 1), "extend": self.extend, "diagonal": self.diagonal, "levels": self.levels,
			"color": self.color, "width": self.width}
		if self.from2:
			d["from2"] = True
		if self.dash != "solid":
			d["dash"] = self.dash
		if self.size != self.SIZE:
			d["size"] = self.size
		if self.style != self.STYLE:
			d["style"] = self.style
		if self.labelat != "right":
			d["labelat"] = self.labelat
		if self.stops:
			d["stops"] = [pt(self.mapToScene(q)) for q in self.stops]
		if self.label:
			d["label"] = self.label
		return d

	def small(self):
		return QLineF(self.p1, self.p2).length() < 4

	# when it is selected, its two points and the right end of the 0 line
	# can be dragged (see handles)
	def handles(self):
		return [self.mapToScene(self.p1), self.mapToScene(self.p2), self.mapToScene(QPointF(self.xs()[1], self.p2.y()))]

	def geom(self):
		return (QPointF(self.p1), QPointF(self.p2), self.right, self.extend)

	def setgeom(self, g):
		self.prepareGeometryChange()
		self.p1, self.p2, self.right, self.extend = QPointF(g[0]), QPointF(g[1]), g[2], g[3]
		self.update()

	def movehandle(self, i, p, start, straight=False):
		p1, p2, right, extend = start
		q = self.mapFromScene(p)
		if i == 0:
			p1 = q
		elif i == 1:
			p2 = q
		else:
			right, extend = q.x(), False
		right = max(right, self.start(p1, p2) + 1) if i == 2 else max(right, p1.x(), p2.x())
		self.setgeom((p1, p2, right, extend))

TEXTBG = "#ffffff"	# the background of a text box, by default
EDITCOLOR = QColor(look.ACCENT)	# the frame of a text box being written
EDITWIDTH, EDITROUND = 1.5, 3	# its width and the radius of its corners
CARETWIDTH = 2	# pixels of its caret, so it shows over a selection
TEXTALPHA = 215	# how opaque its background is, by default (0 to 255)

class TextShape(QGraphicsTextItem):
	"""a text box: text in a style (TEXTSTYLES), with a frame (border) or
	not, on a background color (bg, as opaque as alpha, 0 to 255, the
	text and frame always opaque) or none ("").
	A double click calls edit(self) (its form), or writes in it without
	one; edited is called with the text before and after writing. While
	written, its caret is always shown (not blinking), where keys go"""
	def __init__(self, pos, text, color, size, style="normal", border=True, bg=TEXTBG, alpha=TEXTALPHA):
		super().__init__(text)
		self.kind = "text"
		self.color = color
		self.size = size
		self.style = style
		self.border = border
		self.bg = bg
		self.alpha = alpha
		self.width = 1
		self.edited = None
		self.edit = None
		self.ending = False	# in endedit
		self.before = text
		self.setPos(pos)
		self.setDefaultTextColor(QColor(color))
		self.setfont()
		self.setFlags(FLAGS | QGraphicsItem.GraphicsItemFlag.ItemIsFocusable)
		self.setZValue(ZDRAW + 1)

	def setfont(self):
		self.setFont(textfont(self.size, self.style))

	def setstyle(self, color, width):
		self.color = color
		self.setDefaultTextColor(QColor(color))
		self.update()

	PROPS = ("size", "style", "border", "bg", "alpha")

	def setprops(self, d):
		if "color" in d:
			self.setstyle(d["color"], 1)
		self.prepareGeometryChange()
		for k in self.PROPS:
			if k in d:
				setattr(self, k, d[k])
		self.setfont()
		self.update()

	def setsize(self, size):
		self.setprops({"size": size})

	@inplot
	def paint(self, painter, option, widget=None):
		r = self.boundingRect()
		painter.setPen(mkpen(self.color, 1) if self.border else Qt.PenStyle.NoPen)
		if self.bg:
			painter.setBrush(fillcolor(self, self.bg))
		else:
			painter.setBrush(Qt.BrushStyle.NoBrush)
		painter.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
		option.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus)	# no dashed frames from Qt
		super().paint(painter, option, widget)
		if self.editing():	# being written: one solid frame, so it shows it takes keys, and where
			painter.setPen(QPen(EDITCOLOR, EDITWIDTH))
			painter.setBrush(Qt.BrushStyle.NoBrush)
			painter.drawRoundedRect(r.adjusted(-2, -2, 2, 2), EDITROUND, EDITROUND)
			painter.fillRect(self.caretrect(), QColor(self.color))
		elif self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.setBrush(Qt.BrushStyle.NoBrush)
			painter.drawRect(r.adjusted(-2, -2, 2, 2))

	def editing(self):
		return self.textInteractionFlags() != Qt.TextInteractionFlag.NoTextInteraction

	def caretrect(self):
		"""where its caret is drawn, CARETWIDTH wide, as tall as its line"""
		c = self.textCursor()
		b = c.block()
		lay = b.layout()
		at = c.position() - b.position()
		line = lay.lineForTextPosition(at) if lay is not None else None
		if line is None or not line.isValid():	# not laid out yet: at the start
			m = self.document().documentMargin()
			return QRectF(m, m, CARETWIDTH, QFontMetricsF(self.font()).height())
		x = line.cursorToX(at)
		x = x[0] if isinstance(x, tuple) else x
		top = lay.position() + QPointF(x, line.y())
		return QRectF(top.x() - CARETWIDTH / 2, top.y(), CARETWIDTH, line.height())

	def startedit(self, at=None):
		"""write in it, the caret at point at (its coordinates), or at the end"""
		self.before = self.toPlainText()
		self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
		self.document().documentLayout().setProperty("cursorWidth", 0)	# its own, not blinking: see paint
		self.setCursor(Qt.CursorShape.IBeamCursor)
		for v in (self.scene().views() if self.scene() is not None else []):
			v.setFocus(Qt.FocusReason.OtherFocusReason)	# keys go to the widget with the focus
		self.setFocus()
		if at is not None:
			self.movecaret(at)
			return
		c = self.textCursor()
		c.clearSelection()
		c.movePosition(c.MoveOperation.End)
		self.setTextCursor(c)
		self.update()

	def movecaret(self, at):
		"""its caret at point at (its coordinates), nothing selected"""
		c = self.textCursor()
		c.clearSelection()
		c.setPosition(max(0, self.document().documentLayout().hitTest(at, Qt.HitTestAccuracy.FuzzyHit)))
		self.setTextCursor(c)
		self.update()

	# not being written, it is picked and moved as any drawing: a text
	# item's own handling lost the selection on the click after a double
	# click (it took the press as the text's, which it didn't want)
	def mousePressEvent(self, ev):
		if self.editing():
			super().mousePressEvent(ev)
			self.update()	# its caret
		else:
			QGraphicsItem.mousePressEvent(self, ev)

	def mouseMoveEvent(self, ev):
		if self.editing():
			super().mouseMoveEvent(ev)
			self.update()
		else:
			QGraphicsItem.mouseMoveEvent(self, ev)

	def mouseReleaseEvent(self, ev):
		if self.editing():
			super().mouseReleaseEvent(ev)
		else:
			QGraphicsItem.mouseReleaseEvent(self, ev)

	def mouseDoubleClickEvent(self, ev):
		if not self.editing():
			if self.edit is not None:
				self.edit(self)
			else:
				self.startedit(ev.pos())
			return
		super().mouseDoubleClickEvent(ev)

	def keyPressEvent(self, ev):
		if ev.key() == Qt.Key.Key_Escape:
			self.endedit()
			return
		super().keyPressEvent(ev)
		self.update()	# its caret, where it went


	def focusOutEvent(self, ev):
		super().focusOutEvent(ev)
		self.endedit()

	def endedit(self):
		"""done writing in it (Esc, a click outside, the focus gone):
		edited is told, once"""
		if not self.editing() or self.ending:
			return
		self.ending = True	# losing the focus on the way calls it again
		self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
		self.clearFocus()
		self.ending = False
		self.unsetCursor()
		self.update()
		c = self.textCursor()
		c.clearSelection()
		self.setTextCursor(c)
		after = self.toPlainText()
		if self.edited is not None:
			self.edited(self, self.before, after)

	def todict(self):
		return {"kind": "text", "pos": pt(self.scenePos()), "text": self.toPlainText(),
			"color": self.color, "size": self.size, "style": self.style, "border": self.border, "bg": self.bg,
			"alpha": self.alpha}

	def small(self):
		return False

ZGREEN, ZRED = "#089981", "#f23645"	# the target and stop zones, as TradingView's position tools

class TradeShape(QGraphicsItem):
	"""a trade as a long or short position: from its entry point a green
	zone up or down to its target and a red one to its stop, as far right
	as the furthest of its points, and the entry line; with an exit point
	(a trade done), a dashed line to it with a dot. pts are the entry, the
	stop, the target and, maybe, the exit, in image coordinates. label is
	shown by the exit or the entry (Long #7). pricefn(y), when set (data
	charts), gives the price at y, to tag the levels with their prices and
	points; else they say the ratio of target to stop. While it is being
	drawn (step "stop" or "target") the point of that step follows the
	mouse. textat says where its tags go: "right" of its zones (the
	default, so the candles in it are seen) or in their "middle"; on a
	data chart they tell only the points of each level from the entry.
	Double clicked, edit asks for its label and that."""
	PROPS = ("label", "textat")
	TEXTATS = (("Right of it", "right"), ("In the middle", "middle"))

	def __init__(self, pts, label="", width=1.0, textat="right"):
		super().__init__()
		self.kind = "trade"
		self.pts = [QPointF(p) for p in pts]
		while len(self.pts) < 3:
			self.pts.append(QPointF(self.pts[0]))
		self.label = label
		self.color = ZGREEN	# for setstyle, unused
		self.width = width
		self.step = None	# "stop" or "target" while it is being drawn
		self.pricefn = None
		self.axesfn = None	# on a data chart: () -> (x of the price axis, y of the time axis, the time at x as text)
		self.textat = textat if textat in ("right", "middle") else "right"
		self.edit = None
		self.setFlags(FLAGS)
		self.setZValue(ZDRAW)

	def setstyle(self, color, width):
		self.prepareGeometryChange()
		self.width = width
		self.update()

	def setprops(self, d):
		setprops(self, d)

	def font(self):
		f = QFont()
		f.setPixelSize(13)
		return f

	def dir(self):
		"""1 for a long (the target over the entry), -1 for a short"""
		e, s, t = self.pts[:3]
		if t.y() != e.y():
			return 1 if t.y() < e.y() else -1
		return 1 if s.y() > e.y() else -1

	def right(self):
		"""the x where its zones end"""
		e = self.pts[0]
		return max([p.x() for p in self.pts] + [e.x() + 12])

	def setpoint(self, i, p):
		"""move point i (0 entry, 1 stop, 2 target, 3 exit) to scene point p"""
		self.prepareGeometryChange()
		self.pts[i] = self.mapFromScene(p)
		if self.step == "stop":	# the target goes with it until it is set
			self.pts[2] = QPointF(self.pts[1].x(), self.pts[0].y())
		self.update()

	def levelat(self, q, reach):
		"""the point (1 stop, 2 target, 0 entry) whose level, the line of
		its zone from the entry to the right of it, is within reach of
		scene point q, the nearest; else the stop or target whose zone q
		is in; or None"""
		p = self.mapFromScene(q)
		e = self.pts[0]
		if not e.x() - reach <= p.x() <= self.right() + reach * 8:	# (its tags, right of it)
			return None
		best = None
		for i in (1, 2, 0):
			d = abs(p.y() - self.pts[i].y())
			if d <= reach and (best is None or d < best[0]):
				best = (d, i)
		if best:
			return best[1]
		if p.x() <= self.right():	# inside its stop or target zone: that level
			for i in (1, 2):
				lo, hi = sorted((e.y(), self.pts[i].y()))
				if lo <= p.y() <= hi:
					return i
		return None

	def tags(self):
		"""(text, y, color) of the target, stop and exit, and the label"""
		e, s, t = self.pts[:3]
		d = self.dir()
		pf = self.pricefn
		if pf is not None and pf(e.y()) is None:	# not on a data chart
			pf = None
		out = []
		def pts(y):
			return (pf(y) - pf(e.y())) * d
		if pf is not None:	# the points from the entry, named as TradingView does (RoadBook reads them)
			if t.y() != e.y():
				out.append((f"Target: {pts(t.y()):+.2f}", t.y(), ZGREEN))
			if s.y() != e.y():
				out.append((f"Stop: {pts(s.y()):+.2f}", s.y(), ZRED))
			entry = f"{pts(self.pts[3].y()):+.2f}" if len(self.pts) > 3 else ""
		else:
			r = abs(t.y() - e.y()) / abs(s.y() - e.y()) if s.y() != e.y() else None
			if t.y() != e.y():
				out.append((f"Target{f'  R {r:.2f}' if r else ''}", t.y(), ZGREEN))
			if s.y() != e.y():
				out.append(("Stop", s.y(), ZRED))
			entry = ""
		lab = " ".join(x for x in (self.label, entry) if x)
		if lab:
			out.append((lab, e.y(), "#5a6473"))
		return out

	def boundingRect(self):
		xs = [p.x() for p in self.pts] + [self.right()]
		ys = [p.y() for p in self.pts]
		fm = QFontMetricsF(self.font())
		w = max((fm.horizontalAdvance(t) for t, _, _ in self.tags()), default=0) + 20
		r = QRectF(QPointF(min(xs) - 8, min(ys) - fm.height() - 10), QPointF(max(xs) + w, max(ys) + fm.height() + 10))
		ax = self.axes()
		if ax is not None:	# its tags on the axes too
			sc = self.scene()
			if sc is not None:
				r = r.united(self.mapRectFromScene(sc.sceneRect()))
		return r

	def axes(self):
		ax = self.axesfn() if self.axesfn is not None else None
		return ax if ax is not None and self.pricefn is not None else None

	def axistags(self):
		"""[(rect, text, color)] in scene coordinates: the entry's and the
		exit's prices on the price axis and times on the time axis, the
		exit's left out where it would be over the entry's; the times green
		for the entry and red for the exit, as TradingView's (RoadBook
		reads them so)"""
		ax = self.axes()
		if ax is None:
			return []
		px, ty, timeat = ax
		fm = QFontMetricsF(self.font())
		h = fm.height() + 4
		pts = [(self.pts[0], QColor(37, 125, 224))]
		if len(self.pts) > 3:
			won = (self.pts[0].y() - self.pts[3].y()) * self.dir() > 0
			pts.append((self.pts[3], QColor(ZGREEN if won else ZRED)))
		out, prices, times = [], [], []
		for i, (p, col) in enumerate(pts):
			sp = self.mapToScene(p)
			price = self.pricefn(p.y())
			if price is not None:
				text = f"{price:.2f}"
				r = QRectF(px + 1, sp.y() - h / 2, fm.horizontalAdvance(text) + 10, h)
				if not any(r.intersects(q) for q in prices):
					prices.append(r)
					out.append((r, text, col))
			text = timeat(sp.x())
			if text:
				w = fm.horizontalAdvance(text) + 10
				r = QRectF(sp.x() - w / 2, ty + 1, w, h)
				if not any(r.intersects(q) for q in times):
					times.append(r)
					out.append((r, text, QColor(ZRED if i else ZGREEN)))
		return out

	def shape(self):
		e = self.pts[0]
		path = QPainterPath()
		for p in self.pts[1:3]:
			path.addRect(QRectF(QPointF(e.x(), min(e.y(), p.y()) - 3), QPointF(self.right(), max(e.y(), p.y()) + 3)))
		return path

	def paint(self, painter, option, widget=None):
		painter.setRenderHint(painter.RenderHint.Antialiasing)
		e, s, t = self.pts[:3]
		xr = self.right()
		for p, col in ((t, ZGREEN), (s, ZRED)):
			if p.y() == e.y():
				continue
			fill = QColor(col)
			fill.setAlpha(70)
			painter.fillRect(QRectF(QPointF(e.x(), min(e.y(), p.y())), QPointF(xr, max(e.y(), p.y()))), fill)
			edge = QColor(col)
			edge.setAlpha(170)
			painter.setPen(QPen(edge, 1))
			painter.drawLine(QPointF(e.x(), p.y()), QPointF(xr, p.y()))
		painter.setPen(QPen(QColor(90, 100, 115), max(1.5, self.width)))
		painter.drawLine(QPointF(e.x(), e.y()), QPointF(xr, e.y()))
		if len(self.pts) > 3:	# where it went out
			x = self.pts[3]
			won = (e.y() - x.y()) * self.dir() > 0
			col = QColor(ZGREEN if won else ZRED)
			pen = QPen(col, 1.6, Qt.PenStyle.DashLine)
			painter.setPen(pen)
			painter.drawLine(e, x)
			painter.setPen(QPen(QColor("white"), 1.5))
			painter.setBrush(col)
			painter.drawEllipse(x, 4.5, 4.5)
		painter.setPen(QPen(QColor("white"), 1.5))
		painter.setBrush(QColor(37, 125, 224))
		painter.drawEllipse(e, 4.5, 4.5)
		painter.setBrush(Qt.BrushStyle.NoBrush)
		f = self.font()
		painter.setFont(f)
		fm = QFontMetricsF(f)
		mid = (e.x() + xr) / 2
		axis = [self.mapRectFromScene(r) for r, _, _ in self.axistags()]
		for text, y, col in self.tags():
			w, h = fm.horizontalAdvance(text) + 10, fm.height() + 4
			above = y < e.y() or (y == e.y() and self.dir() < 0)
			if y == e.y() or self.textat == "right":	# right of the zones, the candles in them seen
				r = QRectF(xr + 6, y - h / 2, w, h)
				if any(r.intersects(q) for q in axis):	# under a tag of the axis: above or below its level
					r.translate(0, -h / 2 - 3 if above or y == e.y() else h / 2 + 3)
			else:
				r = QRectF(mid - w / 2, (y - h - 3) if above else (y + 3), w, h)
			painter.fillRect(r, QColor(col))
			painter.setPen(QColor("white"))
			painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
		for r, text, col in self.axistags():	# its prices and times, on the axes
			r = self.mapRectFromScene(r)
			painter.fillRect(r, col)
			painter.setPen(QColor("white"))
			painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
		if self.isSelected():
			selpen(painter, getattr(self, "color", None))
			painter.drawRect(self.shape().boundingRect())

	def todict(self):
		d = {"kind": "trade", "points": [pt(self.mapToScene(p)) for p in self.pts], "width": self.width}
		if self.label:
			d["label"] = self.label
		if self.textat != "right":
			d["textat"] = self.textat
		return d

	def mouseDoubleClickEvent(self, ev):
		if self.edit is not None:
			self.edit(self)
			return
		super().mouseDoubleClickEvent(ev)

	def small(self):
		e = self.pts[0]
		return all(abs(p.y() - e.y()) < 2 for p in self.pts[1:3])

	def handles(self):
		return [self.mapToScene(p) for p in self.pts]

	def geom(self):
		return [QPointF(p) for p in self.pts]

	def setgeom(self, g):
		self.prepareGeometryChange()
		self.pts = [QPointF(p) for p in g]
		self.update()

	def movehandle(self, i, p, start, straight=False):
		pts = [QPointF(q) for q in start]
		pts[i] = self.mapFromScene(p)
		if i == 0:	# the entry moves the zones with it
			dy = pts[0].y() - start[0].y()
			for k in (1, 2):
				pts[k] = QPointF(pts[k].x(), pts[k].y() + dy)
		self.setgeom(pts)

def corners(r):
	"""the corners of rectangle r, clockwise from the top left"""
	return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

def sides(r):
	"""the middle of the left, right, top and bottom sides of rectangle r"""
	c = r.center()
	return [QPointF(r.left(), c.y()), QPointF(r.right(), c.y()), QPointF(c.x(), r.top()), QPointF(c.x(), r.bottom())]

def reshaped(r, i, q, straight=False):
	"""rectangle r with its handle i (corners, then sides) dragged to q"""
	r = QRectF(r)
	if i >= 4:
		{4: r.setLeft, 5: r.setRight, 6: r.setTop, 7: r.setBottom}[i](q.x() if i < 6 else q.y())
		return r.normalized()
	c = corners(r)[i]
	if straight:
		q = QPointF(q)
		if abs(q.x() - c.x()) >= abs(q.y() - c.y()):
			q.setY(c.y())
		else:
			q.setX(c.x())
	return QRectF(corners(r)[(i + 2) % 4], q).normalized()

def selpen(painter, color=None):
	"""the dashed pen of the outline of a shape selected: in its color"""
	p = QPen(QColor(color or look.ACCENT), 0, Qt.PenStyle.DashLine)
	painter.setPen(p)

def pt(p):
	return [round(p.x(), 1), round(p.y(), 1)]

def stopsof(d):
	"""the points where shape d, as saved, stops extending (see LineShape)"""
	return [QPointF(float(q[0]), float(q[1])) for q in d.get("stops", [])]

def rct(r):
	return [round(r.x(), 1), round(r.y(), 1), round(r.width(), 1), round(r.height(), 1)]

def fromdict(d):
	"""the item for a shape saved by todict, or None"""
	k = d.get("kind")
	color = d.get("color", "#e53935")
	try:
		dash = str(d.get("dash", "solid"))
		label = {"label": str(d.get("label", "")), "labelcolor": d.get("labelcolor"),
			"valign": str(d.get("valign", "above")), "align": str(d.get("align", "center")),
			"size": float(d.get("size", LABELSIZE)), "style": str(d.get("style", LABELSTYLE))}
		if k in ("line", "arrow"):
			return LineShape(QPointF(*d["p1"]), QPointF(*d["p2"]), color, float(d.get("width", 3)), k == "arrow",
				dash, **label, extend=d.get("extend"), mark=bool(d.get("mark")), stops=stopsof(d))
		if k == "circle":
			return CircleShape(QRectF(*d["rect"]), color, float(d.get("width", 3)), dash, **label,
				fill=d.get("fill"), alpha=int(d.get("alpha", FILLALPHA)))
		if k == "rect":
			return RectShape(QRectF(*d["rect"]), color, float(d.get("width", 3)), d.get("fill"),
				int(d.get("alpha", FILLALPHA)), bool(d.get("middle")), str(d.get("label", "")), str(d.get("align", "center")),
				d.get("midcolor"), d.get("labelcolor"), dash, float(d.get("size", LABELSIZE)), str(d.get("style", LABELSTYLE)))
		if k == "image":
			img = pngimage(str(d["png"]))
			return ImageShape(QRectF(*d["rect"]), img) if not img.isNull() else None
		if k == "pencil":
			pts = [QPointF(*p) for p in d["points"]]
			return PencilShape(pts, color, float(d.get("width", 3)), dash) if pts else None
		if k == "fib":
			return FibShape(QPointF(*d["p1"]), QPointF(*d["p2"]), [float(l) for l in d["levels"]], color,
				float(d.get("width", 1)), float(d["right"]), bool(d.get("extend")), bool(d.get("diagonal")),
				dash, float(d.get("size", FibShape.SIZE)), bool(d.get("from2")), str(d.get("labelat", "right")),
				str(d.get("style", FibShape.STYLE)), stopsof(d), str(d.get("label", "")))
		if k == "trade":
			pts = [QPointF(*p) for p in d["points"]]
			return TradeShape(pts, str(d.get("label", "")), float(d.get("width", 1)), str(d.get("textat", "right"))) if pts else None
		if k == "text":
			return TextShape(QPointF(*d["pos"]), str(d.get("text", "")), color, int(d.get("size", 18)),
				str(d.get("style", "normal")), bool(d.get("border", True)), str(d.get("bg", TEXTBG) or ""),
				int(d.get("alpha", TEXTALPHA)))
	except (KeyError, TypeError, ValueError):
		pass
	return None

def haslook(it, look):
	"""whether drawing it has look (a saved one, see drawbar.SHAPEKEYS, or
	a fib set): every property look has, as it has it"""
	def same(a, b):
		if isinstance(a, str) and isinstance(b, str):
			return a.lower() == b.lower()
		if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
			return abs(a - b) < 1e-6
		if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
			return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
		return a == b
	return all(hasattr(it, k) and same(getattr(it, k), v) for k, v in look.items())

def relook(data, kind, old, new):
	"""drawing data (as saved) with its shapes of kind that have look old
	(see haslook) given look new, the rest as it was: (data, how many)"""
	shapes, n = [], 0
	for d in (data or {}).get("shapes", []):
		it = fromdict(d) if isinstance(d, dict) and d.get("kind") == kind else None
		if it is not None and haslook(it, old):
			d = {**d, **new}
			n += 1
		shapes.append(d)
	return ({**data, "shapes": shapes} if n else data), n

def relookfiles(top, kind, old, new):
	"""the drawing files (DRAWEXT) under directory top with relook
	written back: how many drawings changed. OSError if one can't be
	written; one that can't be read is left as it is"""
	n = 0
	for root, _, names in os.walk(top):
		for name in names:
			if not name.endswith(DRAWEXT):
				continue
			p = os.path.join(root, name)
			try:
				with open(p, encoding="utf-8") as f:
					data = json.load(f)
			except (OSError, ValueError):
				continue
			if not isinstance(data, dict):
				continue
			data, k = relook(data, kind, old, new)
			if not k:
				continue
			tmp = p + ".tmp"
			with open(tmp, "w", encoding="utf-8") as f:
				json.dump(data, f, ensure_ascii=False, indent=1)
			os.replace(tmp, p)
			n += k
	return n

# ---- undo commands ----

class AddCmd(QUndoCommand):
	def __init__(self, scene, item, text="Add"):
		super().__init__(f"{text} {item.kind}")
		self.scene, self.item = scene, item
		self.first = item.scene() is scene	# drawn already

	def redo(self):
		if self.first:
			self.first = False
			return
		self.scene.addItem(self.item)

	def undo(self):
		self.item.setSelected(False)
		self.scene.removeItem(self.item)

class DeleteCmd(QUndoCommand):
	def __init__(self, scene, items):
		super().__init__("Delete")
		self.scene, self.items = scene, list(items)

	def redo(self):
		for it in self.items:
			it.setSelected(False)
			self.scene.removeItem(it)

	def undo(self):
		for it in self.items:
			self.scene.addItem(it)

class MoveCmd(QUndoCommand):
	def __init__(self, moves):
		super().__init__("Move")
		self.moves = moves	# [(item, old pos, new pos)]
		self.first = True

	def redo(self):
		if self.first:
			self.first = False
			return
		for it, _, new in self.moves:
			it.setPos(new)

	def undo(self):
		for it, old, _ in self.moves:
			it.setPos(old)

class GeomCmd(QUndoCommand):
	"""a drawing reshaped by dragging one of its handles"""
	def __init__(self, item, before, after):
		super().__init__(f"Reshape {item.kind}")
		self.item, self.before, self.after = item, before, after
		self.first = True

	def redo(self):
		if self.first:
			self.first = False
			return
		self.item.setgeom(self.after)

	def undo(self):
		self.item.setgeom(self.before)

class TextCmd(QUndoCommand):
	def __init__(self, item, before, after):
		super().__init__("Edit text")
		self.item, self.before, self.after = item, before, after
		self.first = True

	def redo(self):
		if self.first:
			self.first = False
			return
		self.item.setPlainText(self.after)

	def undo(self):
		self.item.setPlainText(self.before)

class PropsCmd(QUndoCommand):
	"""other properties of a drawing (its PROPS, color and width)"""
	def __init__(self, item, before, after):
		super().__init__(f"Change {item.kind}")
		self.item, self.before, self.after = item, dict(before), dict(after)

	def redo(self):
		self.item.setprops(self.after)

	def undo(self):
		self.item.setprops(self.before)

class LevelsCmd(QUndoCommand):
	"""other levels for Fibonacci drawings"""
	def __init__(self, items, levels, diagonal=False, from2=None):
		super().__init__("Change levels")
		self.changes = [(it, list(it.levels), it.diagonal, it.from2) for it in items]
		self.levels = list(levels)
		self.diagonal = diagonal
		self.from2 = from2	# None keeps it

	def redo(self):
		for it, _, _, _ in self.changes:
			it.setlevels(self.levels, self.diagonal, self.from2)

	def undo(self):
		for it, old, diag, f2 in self.changes:
			it.setlevels(old, diag, f2)

class StyleCmd(QUndoCommand):
	"""a new color or width (None keeps the old one) for items"""
	def __init__(self, items, color, width):
		super().__init__("Change style")
		self.changes = [(it, it.color, it.width) for it in items]
		self.color, self.width = color, width

	def redo(self):
		for it, c, w in self.changes:
			it.setstyle(self.color or c, self.width if self.width is not None else w)

	def undo(self):
		for it, c, w in self.changes:
			it.setstyle(c, w)

# ---- the history of the drawings of each image ----

def samedata(a, b):
	"""whether drawings a and b, as saved, are the same, give or take a
	pixel (they may have been moved to another chart and back)"""
	def flat(x):
		if isinstance(x, dict):
			return [(k, flat(v)) for k, v in sorted(x.items())]
		if isinstance(x, (list, tuple)):
			return [flat(v) for v in x]
		return x
	def near(x, y):
		if isinstance(x, (int, float)) and isinstance(y, (int, float)):
			return abs(x - y) <= 1.5
		if isinstance(x, list) and isinstance(y, list):
			return len(x) == len(y) and all(near(u, v) for u, v in zip(x, y))
		if isinstance(x, tuple) and isinstance(y, tuple):
			return len(x) == len(y) and all(near(u, v) for u, v in zip(x, y))
		return x == y
	return near(flat(a or {}), flat(b or {}))

class History(QObject):
	"""the undo and redo of the drawings of each image (key), for as long as
	the app runs: showing another image, or the same one again (a chart
	drawn again), keeps them. It looks like a QUndoStack: the commands of
	the image shown go to a QUndoStack (live), and each state the drawings
	go through is kept, as saved (snap(): see ImageView.canonical), so the
	steps before the image was shown again are undone by putting back the
	drawings of then (restore(data))"""
	canUndoChanged = Signal(bool)
	canRedoChanged = Signal(bool)
	undoTextChanged = Signal(str)
	redoTextChanged = Signal(str)
	indexChanged = Signal(int)

	def __init__(self, snap, restore, parent=None):
		super().__init__(parent)
		self.snap, self.restore = snap, restore
		self.live = QUndoStack(self)
		self.hists = {}		# key -> {"states": [data], "texts": [text of each step], "at": state shown}
		self.key = None
		self.base = 0	# the state the live stack starts at
		self.depth = 0	# macros open
		self.macro = ""

	def hist(self):
		h = self.hists.get(self.key)
		if h is None:
			h = self.hists[self.key] = {"states": [self.snap()], "texts": [], "at": 0}
		return h

	def start(self, key):
		"""the image of key is shown, with its drawings: go on with its steps.
		If they are not as they were (read again, as saved) that is one more step"""
		self.live.clear()
		self.depth = 0
		if self.key is None:
			self.hists.pop(None, None)
		self.key = key
		h = self.hists.get(key)
		now = self.snap()
		if h is None or key is None:
			h = self.hists[key] = {"states": [now], "texts": [], "at": 0}
		elif not samedata(h["states"][h["at"]], now):
			self.cut(h)
			h["states"].append(now)
			h["texts"].append("Reload")
			h["at"] += 1
		self.base = h["at"]
		self.changed()

	def cut(self, h):
		"""drop the steps that could be redone"""
		del h["states"][h["at"] + 1:]
		del h["texts"][h["at"]:]

	def push(self, cmd):
		self.live.push(cmd)
		if self.depth == 0:
			self.record(cmd.text())

	def beginMacro(self, text):
		if self.depth == 0:
			self.macro = text
		self.depth += 1
		self.live.beginMacro(text)

	def endMacro(self):
		self.live.endMacro()
		self.depth -= 1
		if self.depth == 0:
			self.record(self.macro)

	def record(self, text):
		h = self.hist()
		h["at"] = self.base + self.live.index() - 1
		self.cut(h)
		h["states"].append(self.snap())
		h["texts"].append(text)
		h["at"] += 1
		self.changed()

	def jump(self, at):
		"""show state at of the image, from what was kept"""
		h = self.hist()
		h["at"] = at
		self.live.clear()
		self.base = at
		self.restore(h["states"][at])
		self.changed()

	def undo(self):
		h = self.hist()
		if self.live.canUndo():
			self.live.undo()
			h["at"] = self.base + self.live.index()
			self.changed()
		elif h["at"] > 0:
			self.jump(h["at"] - 1)

	def redo(self):
		h = self.hist()
		if self.live.canRedo():
			self.live.redo()
			h["at"] = self.base + self.live.index()
			self.changed()
		elif h["at"] < len(h["states"]) - 1:
			self.jump(h["at"] + 1)

	def clear(self):
		"""forget the steps of the image shown"""
		self.live.clear()
		self.base = 0
		self.hists[self.key] = {"states": [self.snap()], "texts": [], "at": 0}
		self.changed()

	def count(self):
		return len(self.hist()["texts"])

	def index(self):
		return self.hist()["at"]

	def canUndo(self):
		return self.index() > 0

	def canRedo(self):
		return self.index() < self.count()

	def undoText(self):
		return self.hist()["texts"][self.index() - 1] if self.canUndo() else ""

	def redoText(self):
		return self.hist()["texts"][self.index()] if self.canRedo() else ""

	def changed(self):
		self.canUndoChanged.emit(self.canUndo())
		self.canRedoChanged.emit(self.canRedo())
		self.undoTextChanged.emit(self.undoText())
		self.redoTextChanged.emit(self.redoText())
		self.indexChanged.emit(self.index())
