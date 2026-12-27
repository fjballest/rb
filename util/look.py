#
# the look of the apps' chrome (Slate): slate ink, one accent blue for
# all that is picked, the tools of a toolbar in white boxes on a light
# bar, flat keys in segmented boxes. The candles and the drawings keep
# their own colors.
#
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QToolButton

ACCENT = "#2962ff"	# what is picked: tools on, the pane selected, handles, grips
ACCENTDARK = "#1d4ed8"	# and under the mouse
INK = "#2b3340"	# the text and glyphs of the chrome
TINTOP = 0.28	# the opacity of an icon's duotone layer, in ACCENT
BAR = "#f7f8fa"	# the toolbars
EDGE = "#d3d8df"	# the outline of a box of tools or keys
DIVIDER = "#e3e6eb"	# between the keys of a box, and under a header
HOVER = "#eef2f8"	# a tool or key under the mouse
CHECKED = "#dbe5ff"	# a tool or key that is on
KEYINK = "#475569"	# the glyphs of keys
DOTINK = "#94a3b8"	# the dots of a handle that drags
HEAD = "#f3f5f8"	# a chart's header strip, under its title
TAG = "#2b3340"	# the crosshair's tags
BOXROUND = 6	# the radius of a box's corners, pixels
KEYROUND = 4	# and of a key's
ARROW = 6	# the side of the arrow of a tool button with a menu, pixels

TOOLSTYLE = f"""
QToolBar {{ border: none; spacing: 2px; padding: 3px 6px; }}
QToolBar::separator {{ width: 10px; }}
QToolButton {{ border: none; border-radius: {KEYROUND}px; padding: 2px 3px; color: {INK}; background: transparent; }}
QToolButton:hover {{ background: {HOVER}; }}
QToolButton:checked, QToolButton:pressed {{ background: {CHECKED}; }}
QToolButton[popupMode="1"] {{ padding-right: 13px; }}
QToolButton::menu-button {{ border: none; width: 12px; }}
QToolButton::menu-arrow, QToolButton::menu-indicator {{ width: {ARROW}px; height: {ARROW}px; }}
"""

def isdark(w):
	"""whether widget w is drawn light on dark: then it keeps the system's look"""
	return w.palette().color(QPalette.ColorRole.Window).lightness() < 128

class ToolBoxes(QObject):
	"""paints a toolbar: the bar, a line under it, and a white box around
	each run of its tool buttons (separators, combos and other widgets
	end a run); the buttons paint themselves over it"""
	def eventFilter(self, tb, ev):
		if ev.type() != QEvent.Type.Paint:
			return False
		p = QPainter(tb)
		p.fillRect(tb.rect(), QColor(BAR))
		p.setPen(QColor(EDGE))
		p.drawLine(0, tb.height() - 1, tb.width(), tb.height() - 1)
		p.setRenderHint(QPainter.RenderHint.Antialiasing)
		p.setPen(QPen(QColor(EDGE), 1))
		p.setBrush(QColor("white"))
		for r in toolruns(tb):
			p.drawRoundedRect(QRectF(r).adjusted(-1.5, -1.5, 1.5, 1.5), BOXROUND, BOXROUND)
		p.end()
		return True

def toolruns(tb):
	"""the rectangles of the runs of tool buttons of toolbar tb shown"""
	runs, run = [], None
	for a in tb.actions():
		w = tb.widgetForAction(a)
		if a.isSeparator() or not isinstance(w, QToolButton):
			run = None
			continue
		if not a.isVisible() or w is None or not w.isVisible():
			continue
		if run is None:
			run = w.geometry()
			runs.append(run)
		else:
			runs[-1] = run = run.united(w.geometry())
	return runs

_boxes = ToolBoxes()

def toolbar(tb):
	"""give toolbar tb the look, unless the system draws dark"""
	if isdark(tb):
		return
	tb.setStyleSheet(TOOLSTYLE)
	tb.installEventFilter(_boxes)

def paintkeys(p, rects, hot=None, on=None):
	"""a white box of keys side by side, rects (QRectF, touching), with
	a line between two: key hot (an index, or None) under the mouse, key
	on checked; the caller draws the glyphs, in keyink(i, hot, on)"""
	box = rects[0]
	for r in rects[1:]:
		box = box.united(r)
	p.save()
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	p.setPen(QPen(QColor(EDGE), 1))
	p.setBrush(QColor("white"))
	p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), KEYROUND, KEYROUND)
	for i, r in enumerate(rects):
		fill = HOVER if i == hot else CHECKED if i == on else None
		if fill is not None:
			p.setPen(Qt.PenStyle.NoPen)
			p.setBrush(QColor(fill))
			p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), KEYROUND - 1, KEYROUND - 1)
	p.setPen(QPen(QColor(DIVIDER), 1))
	for r in rects[1:]:
		x = round(r.left()) + 0.5
		p.drawLine(QPointF(x, box.top() + 3), QPointF(x, box.bottom() - 3))
	p.restore()

def keyink(i, hot=None, on=None):
	"""the color of the glyph of key i of a box (see paintkeys)"""
	return QColor(ACCENT if i in (hot, on) else KEYINK)

def paintdots(p, r, hot=False):
	"""the grip of four dots of a handle that drags, in rectangle r"""
	p.save()
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	p.setPen(Qt.PenStyle.NoPen)
	p.setBrush(QColor(ACCENT if hot else DOTINK))
	c = r.center()
	for dx in (-2.5, 2.5):
		for dy in (-2.5, 2.5):
			p.drawEllipse(QPointF(c.x() + dx, c.y() + dy), 1.2, 1.2)
	p.restore()
