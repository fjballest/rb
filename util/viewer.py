#
# the image view: fits the image, zooms with the buttons or double clicks
# (zoom in, zoom in again, back to fit), pans by dragging the image, and
# holds the drawings made on it, in image coordinates. Shared by DayJournal
# and pylg's graphics window.
#
import functools
import json
import os
import subprocess
import sys
import tempfile
import time

from PySide6.QtCore import QEvent, QLineF, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
	QColor, QCursor, QFont, QFontMetricsF, QIcon, QImage, QKeyEvent, QKeySequence, QPainter, QPainterPath, QPalette,
	QPen, QPixmap
)
from PySide6.QtWidgets import (
	QAbstractSpinBox, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGraphicsItem,
	QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
	QPushButton, QSlider, QTextEdit
)

from util import gesture, look
from util.drawing import (
	DRAWCOLOR, DRAWVERSION, DRAWWIDTH, EXTENDS, FIBSETS, AddCmd, History, CircleShape, DeleteCmd, FibShape, GeomCmd, ImageShape, LevelsCmd, LineShape, MoveCmd, PencilShape,
	PropsCmd, RECTSETS, TEXTBG, TEXTSTYLES, TEXTSIZE, RectShape, StyleCmd, TextCmd, TextShape, TradeShape, allprops, fromdict,
	haslook
)

DCLICKZOOM = 2.0
DRAWMIME = "application/x-drawings"	# drawings copied, as saved (see drawingdata)
HANDLE = 7	# the size of the handles of a drawing selected, in pixels
TEXTHOLDMS = 500	# the button held this long on a text box selected writes in it
PASTEPART = 0.4	# of the view, the width and height an image pasted takes at most
GRAB = 16	# how near a point of a drawing (or a level of a position) a drag takes it, in pixels
NOTICEPX = 16	# the size of a notice's text (see setnotice), in pixels
SPINPX = 28	# the busy arc over it
SPINARC = 270	# how much of a circle the arc is, in degrees
SPINSTEP = 30	# how far it turns each SPINMS
SPINMS = 80
OVERMAX = 60	# pixels an image with nothing to scroll goes past its edge under the wheel, at most
OVERSTEP = 14	# pixels a wheel step takes it, fewer as it nears OVERMAX
OVERMS = 40	# ms after the last wheel step it springs back, if not gone OVERPUSH out already
OVERPUSH = 30	# pixels out at which it springs back at once, the rest of that scroll ignored
OVERQUIET = 250	# ms with no wheel that end a scroll (trackpads go on sending it)
SPRINGMS = 16	# a step of the spring back, which takes SPRING of what is left
SPRING = 0.5
TOOLS = ("select", "pencil", "line", "arrow", "circle", "rect", "text", "fib", "trade")
TOOLKEYS = {Qt.Key.Key_S: "select", Qt.Key.Key_P: "pencil", Qt.Key.Key_L: "line", Qt.Key.Key_A: "arrow",
	Qt.Key.Key_C: "circle", Qt.Key.Key_R: "rect", Qt.Key.Key_T: "text", Qt.Key.Key_F: "fib",
	Qt.Key.Key_O: "trade"}
# the keys sent as navigate, and what for; a window can set its own navkeys
# the keys of an image besides its tools' (TOOLKEYS), for the ? popup
# (util/keyhelp.py): their names, or the standard keys
VIEWKEYS = (
	("Tab", "the last drawing tool again"),
	("Space", "the drawing tools at the mouse"),
	("Esc", "drop what is being drawn, and Select"),
	("Del", "delete the drawings selected"),
	("H", "hide or show the drawings"),
	("M", "the magnet, on charts drawn from data"),
	("⇧", "while drawing: lines horizontal or vertical, ellipses round"),
	("Space held", "while placing or dragging a point: as ⇧, no tools"),
	("⌘-drag", "a copy of the drawing, left where let go"),
	((QKeySequence.StandardKey.Copy, QKeySequence.StandardKey.Paste), "copy and paste the drawings selected"),
)

POINTCOLOR = QColor("#e53935")	# the cross of the cursor while the view wants points: drawing, picking, scaling, cropping
POINTCROSS = 21	# its size, in pixels
PICKCOLOR = QColor(255, 109, 0)	# what is picked (see startpick)
PICKDRAG = 4	# pixels of the screen a press moves to pick a span, not a point
PICKREACH = 6	# pixels of the screen a click is from a point picked to drop it

@functools.cache
def pointcursor():
	"""the cursor while the view wants points (see wantspoints): a red
	cross, outlined in white so it shows on dark candles"""
	n = POINTCROSS
	pix = QPixmap(2 * n, 2 * n)
	pix.setDevicePixelRatio(2)
	pix.fill(Qt.GlobalColor.transparent)
	p = QPainter(pix)
	c = n / 2
	for color, w in ((QColor(255, 255, 255, 220), 3.0), (POINTCOLOR, 1.4)):
		p.setPen(QPen(color, w))
		p.drawLine(QPointF(c, 1), QPointF(c, n - 1))
		p.drawLine(QPointF(1, c), QPointF(n - 1, c))
	p.end()
	return QCursor(pix, n // 2, n // 2)

NAVKEYS = {Qt.Key.Key_Left: "prev", Qt.Key.Key_Up: "prev", Qt.Key.Key_Right: "next",
	Qt.Key.Key_Down: "next", Qt.Key.Key_Home: "first", Qt.Key.Key_End: "last"}
TYPEMODS = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier	# of the keys typed for typedkey

class ImageView(QGraphicsView):
	navigate = Signal(str)		# keys for moving through the images (navkeys)
	drawchanged = Signal()		# the drawings changed
	toolchanged = Signal(str)
	crosschanged = Signal(bool)	# the crosshair was turned on or off
	hiddenchanged = Signal(bool)	# the drawings were hidden (True) or shown again
	shapesaved = Signal(str, str, dict)	# the look of a shape of kind was saved with this name
	hint = Signal(str)		# what to do next, while scaling or cropping a panel
	snapchanged = Signal(bool)	# the image has (True) or lost candles for the magnet (see setsnap)
	magnetchanged = Signal(bool)	# the magnet was turned on or off

	def __init__(self, parent=None):
		super().__init__(parent)
		self.setScene(QGraphicsScene(self))
		self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
		self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
		self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
		self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
		gesture.router().idlekey = keyatmouse
		self.pixitem = None
		self.path = None
		self.mode = "fit"	# "fit", "real", or "zoom" to keep the scale
		self.dstep = 0
		self.tool = "select"
		self.color = DRAWCOLOR
		self.width = DRAWWIDTH
		self.textsize = TEXTSIZE	# for text boxes, labels and fib levels
		self.dash = "solid"
		# the mouse works in gestures (see gesture.py and starters): those of
		# the app go before (prestarters) and after (poststarters) those of the
		# drawings; pressfn(ev), the app's, sees each press first
		self.prestarters = []
		self.poststarters = []
		self.pressfn = None
		self.hoverfn = None	# the app's: hoverfn(ev) after the view's own, for a move with no gesture and no button
		self.focusfn = None	# the app's: focusfn() when it takes the focus (it is the current chart)
		self.gestureend = None	# the app's: called when a gesture on the view is over
		# what a gesture is changing, while it does (see keepsimage): the item
		# being drawn, the drawing reshaped, the copy dragged, the drawings moved
		self.drawing = None
		self.reshaping = None
		self.copying = None
		self.moving = False
		# the step of the drawing being drawn, for the hints and the tests:
		# "drag" from the first point; "p2" when that was a click, the second
		# following the mouse till clicked; "right" for where the lines of a
		# fib end; "stop" and "target" of a position; "done" for a moment,
		# unless it was a double click (which extends it)
		self.drawstep = None
		self.lasttool = None	# the tool of the last drawing: Tab takes it again
		self.pricefn = None	# pricefn(y): the price at y of the image, on a data chart (for trade positions)
		self.fiblevels = list(FIBSETS["OTE"])
		self.fibdiagonal = False
		self.fibfrom2 = False	# the next fibs start their lines at the second point
		self.fibstyle = {}		# the width and dash of the next fibs, when their set has them
		self.rectpreset = None	# the RECTSETS entry for the next rectangles, None for a plain one
		self.presets = {}		# kind -> the look for the next shapes of it (see setpreset)
		self.viewport().setMouseTracking(True)	# the hover cursors, and the points placed follow the mouse
		self.mouseat = None		# the viewport point of the last mouse move
		self.scene().selectionChanged.connect(self.viewport().update)	# the handles
		# Del deletes the drawings selected, unless delkey, set by the window,
		# takes it first (to delete the image when the mouse is on a list of
		# them, say): it says if it did
		self.delkey = None
		# Return or Enter calls enterkey, when set by the window (with nothing being typed)
		self.enterkey = None
		self.fibform = None	# see editfib
		# the configurations of a kind of drawing for its context menu: set by
		# the window (the drawing bar), called with the menu, the kind and the
		# drawings, to add them (see contextMenuEvent)
		self.presetmenu = None
		self.menunames = None	# set by the window: the names in the menu of a kind of shape
		# the undo of the drawings of each image, for as long as the app runs:
		# drawings are kept there as saved, moved by canon, when set by the
		# window: (tocanon, fromcanon), to keep them as on the whole chart
		# when it is zoomed, say
		self.canon = None
		self.undo = History(self.canonical, self.restoreshapes, self)
		# the space bar calls spacekey(global point) when set (the drawing
		# bar: the tools at the mouse)
		self.spacekey = None
		# a number typed, maybe followed by letters, and Return call
		# typedkey(what was typed) when set (a time frame: 15m, 1d); Esc
		# drops it, Backspace takes back a key; the tool keys wait for a number
		self.typedkey = None
		self.typed = ""
		self.undo.indexChanged.connect(self.undochanged)
		self.loading = False
		self.navkeys = NAVKEYS
		self.keyhelp = ()	# the app's: [(keys, what they do)] of its own keys (navkeys, enterkey), for the ? popup
		self.resizehook = None	# called when the view changes size
		self.notice = None	# (text, busy) shown instead of an image: why there is none yet (see setnotice)
		self.spin = 0	# the angle of the busy notice's arc, turned by spintimer
		self.spintimer = QTimer(self)
		self.spintimer.setInterval(SPINMS)
		self.spintimer.timeout.connect(self.turnspin)
		self.over = None	# [scene rect, viewport offset] of an image pushed past its edge by the wheel (see overscroll)
		self.overtimer = QTimer(self, singleShot=True, interval=OVERMS)
		self.springtimer = QTimer(self, interval=SPRINGMS)
		self.springtimer.timeout.connect(self.springstep)
		self.overtimer.timeout.connect(self.springtimer.start)
		self.overeat = False	# the rest of a scroll that bounced is ignored (see overscroll)
		self.quiettimer = QTimer(self, singleShot=True, interval=OVERQUIET)
		self.quiettimer.timeout.connect(lambda: setattr(self, "overeat", False))
		self.zoomhook = None	# zoomhook(factor, viewport point), True when it zoomed instead (factor None: all again)
		self.datalike = True	# scrolls zoom, scroll or stretch by where they are, as in a data chart (see wheelzone)
		self.dclickzoom = True	# double clicks on the image zoom; a trackpad double tap always does
		# the crosshair: a horizontal and a vertical line through the mouse,
		# across the image, to compare levels; cross is where, in the scene
		self.crosshair = True
		self.axesfn = None	# a data chart's: () -> (x of its price axis, y of its time axis, the time at x as text)
		self.plotfn = None	# a data chart's: () -> the rect of its plot, where lines extended end
		self.roomfn = None	# and () -> the x where the room past its last candle starts
		self.crossfn = None	# an app's: (p) -> [(rect, text, font, fg, bg)] more tags shown with the crosshair at p
		self.crossxfn = None	# an app's: (x) -> the x the crosshair's vertical goes to for the mouse at x (a candle's middle)
		self.addedfn = None	# an app's: (item) called with each drawing made, before it is kept (see pushadd)
		self.infofn = None	# an app's: (item) -> lines saying what a drawing is, first in its context menu,
					# or (text, fn) for an entry doing fn()
		self.menufn = None	# an app's: (menu, item) adds its own entries to a drawing's context menu, last
		# an app's: (form, item) adds its own rows to the properties form of a
		# drawing (see addrow) and gives what to do once it is closed, or
		# None: fn(ok) -> [undo commands], made part of the change
		self.formfn = None
		self.overfn = None	# an app's: (painter) paints what the crosshair's tags must not hide, over them
		self.shadefn = None	# an app's: () -> [QRectF], scene rects shaded as if behind the image (see SHADE)
		self.inputframe = False	# an app's: a thin border on the view while it gets the input (see getsinput)
		self.renderfn = None	# an app's: (img) -> image img of renderimage with what it shows over the view added
		# the magnet: with it on, the points of drawings go to the open,
		# high, low or close of the candle nearest, where snapfn, a data
		# chart's (see setsnap), finds one
		self.magnet = False
		self.snapfn = None
		self.cross = None
		self.hidden = False	# the drawings are hidden, for this image and the next ones
		self.scaler = None	# while scaling a panel: see startscale
		self.cropper = None	# while cropping the image: see startcrop
		self.picker = None	# while picking drawings, points and spans: see startpick
		self.settool("select")

	def undochanged(self, _index):
		if self.hidden:	# an undo may bring one back
			for it in self.shapes():
				it.setVisible(False)
		self.drawchanged.emit()

	def setdrawingsshown(self, on):
		"""show or hide all the drawings; they are kept, and saved, either way"""
		self.hidden = not on
		if self.hidden:
			self.canceldrawing()
			self.commitedit()
			self.scene().clearSelection()
		for it in self.shapes():
			it.setVisible(on)
		self.viewport().update()
		self.hiddenchanged.emit(self.hidden)

	def togglehidden(self):
		self.setdrawingsshown(self.hidden)

	# ---- image ----
	def setimage(self, path, drawing=None, key=None, pixmap=None):
		"""show the image at path (or pixmap, the image of path, made and
		not saved) with the drawing saved for it; its undo goes on from
		where it was, if it was shown before (key, else path)"""
		if self.keepsimage():
			gesture.router().cancel(self)	# the drawings it was changing go with the image
		else:
			gesture.router().endmode(self)	# a mode (picking, Scale, Crop, ...) was on the image going
		self.scaler = None	# a gesture moving the chart (a drag panning it, its grips) goes on: it draws it
		self.cropper = None
		self.picker = None
		self.commitedit()
		self.notice = None
		self.spintimer.stop()
		self.over = None	# its scene rect is the new image's
		self.overtimer.stop()
		self.springtimer.stop()
		self.loading = True
		self.cross = None
		self.scene().clear()
		self.pixitem = None
		self.path = path
		p = pixmap if pixmap is not None else (QPixmap(path) if path else QPixmap())
		if not p.isNull():
			self.pixitem = QGraphicsPixmapItem(p)
			self.pixitem.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
			self.pixitem.setZValue(0)
			self.scene().addItem(self.pixitem)
			self.scene().setSceneRect(QRectF(p.rect()))
			for d in (drawing or {}).get("shapes", []):
				it = ownedshape(d)
				if it is not None:
					self.additem(it)
		else:
			self.scene().setSceneRect(QRectF())
		if self.mode == "fit":
			self.fit(keep=True)
		elif self.mode == "real":
			self.resetTransform()
		self.undo.start(key if key is not None else path)
		self.loading = False

	def canonical(self):
		"""the drawings as saved, as the window keeps them (see canon)"""
		d = self.drawingdata()
		return self.canon[0](d) if self.canon is not None and d else d

	def restoreshapes(self, data):
		"""put back the drawings of data, from canonical, for undo"""
		if self.canon is not None and data:
			data = self.canon[1](data)
		gesture.router().cancel(self)	# the drawings it was changing go
		self.commitedit()
		self.scene().clearSelection()
		for it in self.shapes():
			self.scene().removeItem(it)
		for d in (data or {}).get("shapes", []):
			it = ownedshape(d)
			if it is not None:
				self.additem(it)
		self.viewport().update()

	def commitedit(self):
		"""end the editing of a text box, if any"""
		t = self.writing()
		if t is not None:
			t.endedit()

	def hasimage(self):
		return self.pixitem is not None

	def setnotice(self, text, busy=False):
		"""no image, but text in the middle of a blank view saying why
		(Starting…, No data), with a turning arc while busy"""
		if self.notice == (text, busy) and not self.hasimage():
			return
		self.setimage(None)
		self.notice = (text, busy)
		if busy:
			self.spintimer.start()
		self.viewport().update()

	def cover(self, text):
		"""text and the turning arc over the image, kept, till the next one
		is shown (setimage): it is being drawn again, for a new size say;
		None takes the cover away"""
		self.notice = (text, True) if text is not None else None
		if text is None:
			self.spintimer.stop()
		else:
			self.spintimer.start()
		self.viewport().update()

	def turnspin(self):
		self.spin = (self.spin + SPINSTEP) % 360
		self.viewport().update()

	def drawnotice(self, painter):
		text, busy = self.notice
		r = QRectF(self.viewport().rect())
		painter.save()
		painter.resetTransform()
		painter.fillRect(r, self.palette().color(QPalette.ColorRole.Base))
		c = self.palette().color(QPalette.ColorRole.PlaceholderText)
		f = painter.font()
		f.setPixelSize(NOTICEPX)
		painter.setFont(f)
		painter.setPen(c)
		painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
		if busy:
			pen = QPen(c, 3)
			pen.setCapStyle(Qt.PenCapStyle.RoundCap)
			painter.setPen(pen)
			a = QRectF(0, 0, SPINPX, SPINPX)
			a.moveCenter(r.center() - QPointF(0, NOTICEPX + SPINPX))
			painter.drawArc(a, -self.spin * 16, SPINARC * 16)
		painter.restore()

	def shapes(self):
		"""the drawn items, in the order they were drawn"""
		return [it for it in self.scene().items(Qt.SortOrder.AscendingOrder) if it is not self.pixitem]

	def drawingdata(self):
		"""the drawings as saved, None when there are none; those the
		window put there from another image say so (see ownedshape)"""
		shapes = [owneddict(it) for it in self.shapes()]
		return {"version": DRAWVERSION, "shapes": shapes} if shapes else None

	def additem(self, it):
		self.scene().addItem(it)
		it.setVisible(not self.hidden)
		if not isinstance(it, TradeShape):	# its tags go on the axes
			it.plotfn = lambda: self.plotfn() if self.plotfn is not None else None
			it.roomfn = lambda: self.roomfn() if self.roomfn is not None else None
		if isinstance(it, TextShape):
			it.edited = self.textedited
			it.edit = self.editshape
		elif isinstance(it, ImageShape):	# no form: it is moved and stretched
			pass
		elif isinstance(it, (RectShape, LineShape, CircleShape)):
			it.edit = self.editshape
			if isinstance(it, LineShape):
				it.axesfn = lambda: self.axesfn() if self.axesfn is not None and self.pricefn is not None else None
				it.pricefn = lambda y: self.pricefn(y) if self.pricefn is not None else None
		elif isinstance(it, FibShape):
			it.edit = self.editfib
		elif isinstance(it, TradeShape):
			it.pricefn = lambda y, it=it: self.priceat(it, y)
			it.edit = self.edittrade
			it.axesfn = lambda: self.axesfn() if self.axesfn is not None else None

	def priceat(self, it, y):
		"""the price at y of shape it, on a data chart, or None"""
		if self.pricefn is None:
			return None
		return self.pricefn(it.mapToScene(QPointF(0, y)).y())

	def appform(self, it):
		"""what the app (formfn) adds to the properties form of drawing it:
		(more(form), the rows it adds, done(ok), what it does when it closes)"""
		done = []
		def more(dlg):
			fn = self.formfn(dlg, it) if self.formfn is not None else None
			if fn is not None:
				done.append(fn)
		return more, lambda ok: [c for fn in done for c in fn(ok)]

	def pushall(self, text, cmds, change):
		"""change() made, with undo commands cmds of the app (see formfn)
		after it, in one undo step called text"""
		if not cmds:
			change()
			return
		self.undo.beginMacro(text)
		change()
		for c in cmds:
			self.undo.push(c)
		self.undo.endMacro()

	def editfib(self, it):
		"""the levels form for fib it, from a double click: fibform, set by
		the window (the drawing bar), asks for them given its levels,
		diagonal, look and whether it is extended right, and gives the new
		ones, or None; the app adds rows of its own (formfn)"""
		if self.fibform is None:
			return
		old = (list(it.levels), it.diagonal, it.from2)
		style = {k: getattr(it, k) for k in FibShape.LOOK}
		geom = it.geom()
		def extended(on):
			"""its geometry extended right or not: no longer extended, the
			lines end at its rightmost point"""
			p1, p2, right, was = geom
			if was and not on:
				right = max(p1.x(), p2.x())
			return (p1, p2, right, bool(on))
		def show(levels, diagonal, from2, *look):	# look: those of LOOK, then extend
			it.setlevels(levels, diagonal, from2)
			it.setprops(dict(zip(FibShape.LOOK, look)))
			it.setgeom(extended(look[-1]))
		more, done = self.appform(it)
		r = self.fibform(list(it.levels), it.diagonal, show=show, from2=it.from2, style=tuple(style.values()),
			extend=it.extend, more=more)
		it.setlevels(*old)	# back as it was: the change is one undo step
		it.setprops(style)
		it.setgeom(geom)
		cmds = done(r is not None)
		if r is None:
			return
		self.pushall("Change fib", cmds, lambda: self.changefib(it, r, style, geom, extended))

	def changefib(self, it, r, style, geom, extended):
		"""fib it changed to r, as the levels form gives it (see editfib),
		from look style and geometry geom"""
		levels, diagonal, from2, *look = r
		new, extend = dict(zip(FibShape.LOOK, look)), look[-1]
		if new == style and bool(extend) == bool(geom[3]):
			self.applyfib([it], levels, diagonal, from2)
			return
		self.undo.beginMacro("Change fib")	# one undo step for all
		self.applyfib([it], levels, diagonal, from2)
		if new != style:
			self.undo.push(PropsCmd(it, style, new))
		if bool(extend) != bool(geom[3]):
			it.setgeom(extended(extend))
			self.undo.push(GeomCmd(it, geom, it.geom()))
		self.undo.endMacro()

	def applyfib(self, items, levels, diagonal, from2=False, style=None):
		"""levels, diagonal and from2 for the fibs items, and the width and
		dash in style, if any, in one undo step"""
		new = (list(levels), bool(diagonal), bool(from2))
		style = dict(style or {})
		levelsto = [it for it in items if (list(it.levels), bool(it.diagonal), bool(it.from2)) != new]
		styleto = [it for it in items if any(getattr(it, k) != v for k, v in style.items())]
		if not levelsto and not styleto:
			return
		self.undo.beginMacro("Change fibs")
		if levelsto:
			self.undo.push(LevelsCmd(items, *new))
		for it in styleto:
			before = {k: getattr(it, k) for k in style}
			it.setprops(style)
			self.undo.push(PropsCmd(it, before, style))
		self.undo.endMacro()

	def applylook(self, kind, old, new):
		"""the drawings of kind with look old (all it has of it, see
		haslook) given look new, in one undo step; how many"""
		items = [it for it in self.shapes() if it.kind == kind and haslook(it, old)]
		if not items:
			return 0
		if kind == "fib" and "levels" in new:	# a fib set; else just a look
			self.applyfib(items, new["levels"], new["diagonal"], new.get("from2", False),
				{k: new[k] for k in FibShape.LOOK if k in new})
		else:
			self.applypreset(items, new)
		return len(items)

	def editshape(self, it):
		"""the dialog for the properties of rectangle, line, arrow, circle
		or text box it; the drawing shows the changes while it is open"""
		before = allprops(it)
		forms = {RectShape: RectDialog, TextShape: TextDialog}
		dlg = forms.get(type(it), ShapeDialog)(it, self)
		more, done = self.appform(it)
		more(dlg)
		if self.menunames is not None:
			dlg.existing |= set(self.menunames(it.kind)) - dlg.fixed
			dlg.namebox.setnames(dlg.existing)
		self.shapedlg = dlg	# for the tests
		dlg.changed.connect(lambda: it.setprops(dlg.props()))
		ok = dlg.exec() == QDialog.DialogCode.Accepted
		after = dict(before)
		after.update(dlg.props())
		dlg.deleteLater()
		saveas = dlg.name() if ok else ""
		cmds = done(ok)
		if ok and after != before:
			self.pushall("Change drawing", cmds, lambda: self.undo.push(PropsCmd(it, before, after)))
		elif ok:
			self.pushall("Change drawing", cmds, lambda: None)
		else:
			it.setprops(before)
		if saveas:	# the window keeps the keys of a look of its kind
			preset = {"color": it.color, "width": it.width, "dash": getattr(it, "dash", "solid")}
			preset.update(after)
			self.shapesaved.emit(it.kind, saveas, preset)
		self.drawchanged.emit()

	def edittrade(self, it):
		"""the label of position it and where its text goes, from a double click"""
		before = allprops(it)
		dlg = QDialog(self)
		dlg.setWindowTitle("Position")
		form = QFormLayout(dlg)
		label = QLineEdit(it.label)
		label.setPlaceholderText("Long #7")
		form.addRow("Label:", label)
		at = combo(TradeShape.TEXTATS, it.textat)
		at.setToolTip("its tags right of it, so the candles in it are seen, or in the middle of its zones")
		form.addRow("Text:", at)
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(dlg.accept)
		bb.rejected.connect(dlg.reject)
		form.addRow(bb)
		self.shapedlg = dlg	# for the tests
		props = lambda: {"label": label.text().strip(), "textat": at.currentData()}
		at.currentIndexChanged.connect(lambda *_: it.setprops(props()))
		ok = dlg.exec() == QDialog.DialogCode.Accepted
		dlg.deleteLater()
		if not ok:
			it.setprops(before)
			return
		after = dict(before, **props())
		if after != before:
			self.undo.push(PropsCmd(it, before, after))
		self.drawchanged.emit()

	def endmenu(self, m, it, p):
		"""add to menu m what ends the extension of drawing it at scene
		point p, or takes it to the edges again; whether it added any"""
		stops = it.stopat(p) if hasattr(it, "stopat") else None
		if stops is not None:
			m.addAction("End Extension Here").triggered.connect(lambda: self.setstops(it, stops, "End extension"))
		if getattr(it, "stops", None):
			m.addAction("Extend Fully Again").triggered.connect(lambda: self.setstops(it, [], "Extend fully"))
		return stops is not None or bool(getattr(it, "stops", None))

	def setstops(self, it, stops, text):
		"""the points where extended drawing it stops, in its coordinates"""
		before = {"stops": list(it.stops)}
		cmd = PropsCmd(it, before, {"stops": list(stops)})
		cmd.setText(text)
		self.undo.push(cmd)
		self.drawchanged.emit()

	def setselprops(self, d, text):
		"""set d on the drawings selected that have those properties, in one undo step"""
		sel = [it for it in self.scene().selectedItems() if set(d) <= set(getattr(it, "PROPS", ()))]
		if not sel:
			return
		self.undo.beginMacro(text)
		for it in sel:
			before = {k: getattr(it, k) for k in d}
			it.setprops(d)
			self.undo.push(PropsCmd(it, before, d))
		self.undo.endMacro()

	def setdash(self, dash):
		"""solid, dash or dot for the lines drawn next, and the ones selected"""
		self.dash = dash
		self.setselprops({"dash": dash}, "Change line style")

	def settextsize(self, size):
		"""the size of the text boxes, labels and fib levels made next, and
		of the ones selected"""
		self.textsize = size
		self.setselprops({"size": size}, "Change text size")

	def clearall(self):
		"""delete every drawing of the image, as one step that can be
		undone; those of others shown on it stay (see ownedshape)"""
		self.canceldrawing()
		shapes = [it for it in self.shapes() if not getattr(it, "owner", None)]
		if shapes:
			self.undo.push(DeleteCmd(self.scene(), shapes))

	# ---- zoom ----
	def scale_(self):
		return self.transform().m11()

	def fit(self, keep=False):
		if not self.pixitem:
			return
		self.mode = "fit"
		self.dstep = 0
		r = self.pixitem.boundingRect()
		v = self.maximumViewportSize()
		s = min(v.width() / r.width(), v.height() / r.height())
		self.resetTransform()
		self.scale(s, s)
		self.refreshcross()

	def realsize(self):
		if self.pixitem:
			self.mode = "real"
			self.resetTransform()
			self.refreshcross()

	def zoom(self, factor, at=None):
		"""zoom by factor keeping the image point at viewport point at in place"""
		if not self.pixitem:
			return
		if self.zoomhook is not None and self.zoomhook(factor, at):
			return
		self.mode = "zoom"
		if at is None:
			at = self.viewport().rect().center()
		before = self.mapToScene(at)
		self.scale(factor, factor)
		after = self.mapToScene(at)
		self.keepat(before, after)

	def keepat(self, before, after):
		"""scroll so scene point before, now at after, is back in place"""
		d = after - before
		t = self.transform()
		self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - round(d.x() * t.m11()))
		self.verticalScrollBar().setValue(self.verticalScrollBar().value() - round(d.y() * t.m22()))
		self.refreshcross()

	BORDER = 70	# pixels by the edges of the view where a scroll stretches the image

	def wheelzone(self, at):
		"""what a scroll at viewport point at does, as on a data chart: "p"
		stretch it up and down (by the left or right edge), "t" stretch it
		sideways (by the top or bottom edge), "s" scroll (elsewhere; with
		nothing to scroll, see overscroll). With shift a scroll zooms
		anywhere, "z" (see datawheel)"""
		r = self.viewport().rect()
		w, h = max(1, r.width()), max(1, r.height())
		bx, by = min(self.BORDER, w / 5), min(self.BORDER, h / 5)
		side, edge = min(at.x(), w - at.x()) / bx, min(at.y(), h - at.y()) / by
		if min(side, edge) < 1:
			return "p" if side <= edge else "t"
		return "s"

	def stretch(self, fx, fy, at):
		"""scale the image by fx sideways and fy up and down, keeping the
		point at viewport point at in place; it stays within 20 times
		as tall as wide, and the other way"""
		t = self.transform()
		k = (t.m22() * fy) / (t.m11() * fx)
		if not 1 / 20 <= k <= 20:
			return
		self.mode = "zoom"
		self.dstep = 0
		before = self.mapToScene(at)
		self.scale(fx, fy)
		self.keepat(before, self.mapToScene(at))

	def unstretch(self, axis, at):
		"""the image as tall as wide again: on axis "p" its height goes back
		to its width's scale, on "t" the other way"""
		t = self.transform()
		a, b = t.m11(), t.m22()
		if abs(a - b) < 1e-9 * max(a, b):
			return
		self.stretch(1, a / b, at) if axis == "p" else self.stretch(b / a, 1, at)

	def datawheel(self, ev):
		"""a scroll on the image, as on a data chart: True when taken"""
		if not self.datalike or self.pixitem is None or ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
			return False
		at = ev.position().toPoint()
		zone = self.wheelzone(at)
		if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:	# zoom around the mouse, anywhere
			zone = "z"
		ad = ev.angleDelta()
		bar = self.verticalScrollBar() if ad.y() else self.horizontalScrollBar()
		if zone == "s" and bar.maximum() > bar.minimum():
			return False	# it scrolls
		if zone == "s":
			step = QPointF(0, ad.y()) if ad.y() else QPointF(ad.x(), 0)
			self.overscroll(step * OVERSTEP / 120)
			return True
		dy = ad.y() or ad.x()
		if not dy:
			return True
		f = 0.85 ** (-dy / 120)	# up zooms in, as on the data charts
		if zone == "z":
			self.dstep = 0
			self.zoom(f, at)
		elif zone == "p":
			self.stretch(1, f, at)
		else:
			self.stretch(f, 1, at)
		return True

	def overscroll(self, step):
		"""the wheel with nothing to scroll that way: the image goes past
		its edge by step (viewport pixels, fewer as it nears OVERMAX),
		showing the space beyond; OVERPUSH out, or once the wheel stops,
		it springs back, and the rest of that scroll is ignored"""
		self.quiettimer.start()
		if self.overeat:
			return
		if self.over is None:
			self.over = [self.sceneRect(), QPointF()]
		self.springtimer.stop()
		o = self.over[1]
		give = max(0.0, 1 - max(abs(o.x()), abs(o.y())) / OVERMAX)
		o = o + step * give
		self.over[1] = QPointF(max(-OVERMAX, min(OVERMAX, o.x())), max(-OVERMAX, min(OVERMAX, o.y())))
		self.placeover()
		if max(abs(self.over[1].x()), abs(self.over[1].y())) >= OVERPUSH:
			self.overeat = True
			self.overtimer.stop()
			self.springtimer.start()
		else:
			self.overtimer.start()

	def overdrag(self, d):
		"""the image dragged by d (viewport pixels) from where it was
		pressed: where it has nothing to scroll that way it follows, less
		and less, up to OVERMAX, and springs back once let go"""
		def pull(x, bar):
			return 0.0 if bar.maximum() > bar.minimum() else OVERMAX * x / (abs(x) + OVERMAX)
		o = QPointF(pull(d.x(), self.horizontalScrollBar()), pull(d.y(), self.verticalScrollBar()))
		if self.over is None:
			if o.isNull():
				return
			self.over = [self.sceneRect(), QPointF()]
		self.overtimer.stop()
		self.springtimer.stop()
		self.over[1] = o
		self.placeover()

	def placeover(self):
		"""the image moved by the offset of over, its scene rect moved the other way"""
		r, o = self.over
		t = self.transform()
		self.setSceneRect(r.translated(-o.x() / (t.m11() or 1), -o.y() / (t.m22() or 1)))

	def springstep(self):
		"""a step of the image going back from past its edge (see overscroll)"""
		if self.over is None:
			self.springtimer.stop()
			return
		o = self.over[1] * (1 - SPRING)
		if o.manhattanLength() < 1:
			self.springtimer.stop()
			self.setSceneRect(self.over[0])
			self.over = None
			return
		self.over[1] = o
		self.placeover()

	def resizeEvent(self, ev):
		super().resizeEvent(ev)
		if self.mode == "fit":
			self.fit()
		if self.resizehook is not None:
			self.resizehook()

	# ---- tools ----
	def settool(self, tool):
		self.canceldrawing()
		self.tool = tool
		if tool != "select":
			self.lasttool = tool
		if tool == "select":
			self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
		else:
			self.setDragMode(QGraphicsView.DragMode.NoDrag)
		self.setcursor()
		self.toolchanged.emit(tool)

	def setcolor(self, color):
		"""the color for what is drawn next, and for the selection"""
		self.color = color
		sel = self.scene().selectedItems()
		if sel:
			self.undo.push(StyleCmd(sel, color, None))

	def setwidth(self, width):
		"""the line width for what is drawn next, and for the selection"""
		self.width = width
		sel = [it for it in self.scene().selectedItems() if not isinstance(it, TextShape)]
		if sel:
			self.undo.push(StyleCmd(sel, None, width))

	def setfiblevels(self, levels, diagonal=False, from2=False, style=None):
		"""the levels for the next fibs, and for the fibs selected, whether
		they have their diagonal, whether their lines start at the second
		point, and their width and dash (style; the bar's when not there)"""
		self.fiblevels = list(levels)
		self.fibdiagonal = diagonal
		self.fibfrom2 = from2
		self.fibstyle = dict(style or {})
		sel = [it for it in self.scene().selectedItems() if isinstance(it, FibShape)]
		if sel:
			self.applyfib(sel, levels, diagonal, from2, style)

	def setpreset(self, kind, preset):
		"""the look for the next shapes of kind (rect, line, arrow, circle: a
		RECTSETS entry or one saved; None for the plain one), and for the
		ones selected"""
		self.presets[kind] = dict(preset) if preset else None
		if kind == "rect":
			self.rectpreset = self.presets[kind]
		sel = [it for it in self.scene().selectedItems() if getattr(it, "kind", "") == kind]
		self.applypreset(sel, preset)

	def applypreset(self, items, preset):
		"""the look preset for the shapes items, in one undo step"""
		if not items or not preset:
			return
		self.undo.beginMacro("Change drawings")
		for it in items:
			before = {k: getattr(it, k) for k in preset}
			it.setprops(preset)
			self.undo.push(PropsCmd(it, before, preset))
		self.undo.endMacro()

	def pushadd(self, it, text="Add"):
		"""drawing it, just made (drawn, pasted or copied), as an undo
		step, after addedfn, when set, saw it"""
		if self.addedfn is not None:
			self.addedfn(it)
		self.undo.push(AddCmd(self.scene(), it, text))

	def drawn(self):
		"""a drawing was done: the select tool, so the next clicks don't draw
		another (Tab takes the tool again)"""
		t = self.tool
		self.settool("select")
		self.lasttool = t

	def canceldrawing(self):
		"""drop a drawing not finished"""
		if self.drawing is not None:
			gesture.router().cancel(self)

	def keepsimage(self):
		"""whether a gesture is changing drawings on the image (see
		drawing, reshaping, copying, moving): the app draws the image
		again only once it is over (gestureend), or they would go"""
		return (self.drawing is not None or self.reshaping is not None or self.copying is not None
			or self.moving)

	def endfib(self, extend):
		"""the fib is done: its lines end where the mouse was, or at the
		right edge of the image when extend"""
		it, self.drawing = self.drawing, None
		if not isinstance(it, FibShape):
			return
		it.setlive(False)
		if extend:
			it.setright(self.sceneRect().right(), True)
		self.pushadd(it)
		self.drawn()

	def endshape(self, extend):
		"""a line, arrow, circle or rectangle is done; extend (a double click
		on its second point) takes a line across the image, an arrow on to the
		edge, and a rectangle to the right edge"""
		it, self.drawing = self.drawing, None
		if it is None:
			return
		if it.small():
			self.scene().removeItem(it)
			return
		if extend and isinstance(it, LineShape) and it.kind == "line":
			it.setprops({"extend": "across"})
		elif extend and isinstance(it, LineShape):
			l = it.line()
			e = it.clipped(it.mapRectFromScene(self.sceneRect()))
			ahead = [q for q in (e.p1(), e.p2()) if QPointF.dotProduct(q - l.p1(), l.p2() - l.p1()) > 0]
			if ahead and QLineF(l.p1(), ahead[0]).length() > l.length():
				it.setgeom(QLineF(l.p1(), ahead[0]))	# its head at the edge
		elif extend and isinstance(it, RectShape):
			r = it.rect()
			r.setRight(it.mapFromScene(QPointF(self.sceneRect().right(), 0)).x())
			it.setgeom(r.normalized())
		self.pushadd(it)
		self.drawn()

	def deleteselected(self):
		sel = self.scene().selectedItems()
		if sel:
			self.undo.push(DeleteCmd(self.scene(), sel))

	def textedited(self, item, before, after):
		"""a text box was edited: an undo step for it, and an empty one goes"""
		new = getattr(item, "new", False)
		item.new = False
		if after.strip() == "":
			if new:
				self.scene().removeItem(item)
				self.drawchanged.emit()
			else:
				item.setPlainText(before)
				self.undo.push(DeleteCmd(self.scene(), [item]))
			return
		if new:
			self.pushadd(item)
		elif after != before:
			self.undo.push(TextCmd(item, before, after))

	# ---- the mouse: gestures (see gesture.py) ----
	def starters(self):
		"""the gestures a press on the image may start, tried in order: the
		app's first ones (prestarters), those of the drawings, the app's
		last ones (poststarters), then the select tool's own"""
		return (self.prestarters + [self.writeclick, self.drawgesture, self.copygesture, self.shiftgesture,
			self.reshapegesture] + self.poststarters + [self.selectgesture])

	def ingesture(self):
		"""whether a gesture on this view is going on"""
		return gesture.router().active(self)

	def scenept(self, at):
		"""the point of the image at viewport point at, inside it"""
		return self.clamp(self.mapToScene(at))

	def isclick(self, press, at):
		"""whether the mouse pressed at viewport point press and let go at
		at made a click there, not a drag: it went less than the drag
		distance, in pixels of the screen. Not the size of the drawing,
		which the magnet makes big for a wobble of a pixel, and a zoom for
		any small move"""
		return (at - press).manhattanLength() < QApplication.startDragDistance()

	def dropped(self, ev):
		"""ev drops what is being drawn: the right button, or Esc (which
		takes the select tool too)"""
		if gesture.iskey(ev, Qt.Key.Key_Escape):
			self.settool("select")
			self.scene().clearSelection()
			return True
		return gesture.ispress(ev, Qt.MouseButton.RightButton)

	def holdon(self, ev):
		"""a gesture taking the click of press ev and nothing else: the
		moves and the release of it"""
		while not gesture.letgo(ev):
			ev = yield

	def writeclick(self, ev):
		"""a click while a text box is written: in it (even on another
		drawing), the caret goes there; elsewhere the writing ends and the
		click does as always"""
		t = self.writing()
		if t is None or not gesture.isfirst(ev):
			return False
		q = self.mapToScene(gesture.at(ev))
		if not t.sceneBoundingRect().contains(q):
			t.endedit()
			return False
		t.movecaret(t.mapFromScene(q))
		yield from self.holdon(ev)

	def drawgesture(self, ev):
		"""a press with a drawing tool: draws it, as the tool does (see
		drawtwo, drawfib, drawtrade, drawpencil); text puts a box to write in"""
		if self.tool == "select" or self.pixitem is None or ev.type() != QEvent.Type.MouseButtonPress:
			return False
		if ev.button() != Qt.MouseButton.LeftButton:
			return False
		p = self.mapToScene(gesture.at(ev))
		if not self.sceneRect().contains(p):
			yield from self.holdon(ev)	# drawings go on the image
			return
		if self.hidden:
			self.setdrawingsshown(True)	# drawing shows them again
		focus = self.scene().focusItem()
		if focus is not None:
			focus.clearFocus()	# ends editing a text
		self.scene().clearSelection()
		if self.tool not in ("pencil", "text"):
			p = self.snap(p)
		it = self.newshape(p)
		if it is None:
			return
		self.drawing = it
		self.additem(it)
		self.setcross(None)	# no crosshair while drawing
		try:
			if isinstance(it, FibShape):
				r = yield from self.drawfib(ev, it)
			elif isinstance(it, TradeShape):
				r = yield from self.drawtrade(ev, it)
			elif isinstance(it, PencilShape):
				r = yield from self.drawpencil(ev, it)
			else:
				r = yield from self.drawtwo(ev, it)
		finally:
			self.drawstep = None
			if self.drawing is it:	# dropped, not done
				self.drawing = None
				if it.scene() is not None:
					self.scene().removeItem(it)
		return r

	def newshape(self, p):
		"""the drawing the tool starts at scene point p, its look the next
		one's; None for a text box, put there to write in"""
		d = {"dash": self.dash, "size": self.textsize}
		if self.tool in ("line", "arrow", "circle"):
			d.update(self.presets.get(self.tool) or {})
		if self.tool in ("line", "arrow"):
			return LineShape(p, p, d.pop("color", self.color), d.pop("width", self.width), self.tool == "arrow", **d)
		if self.tool == "pencil":
			return PencilShape([p], self.color, self.width, self.dash)
		if self.tool == "circle":
			return CircleShape(QRectF(p, p), d.pop("color", self.color), d.pop("width", self.width), **d)
		if self.tool == "rect":
			d.update(self.rectpreset or {})
			return RectShape(QRectF(p, p), d.pop("color", self.color), d.pop("width", self.width), **d)
		if self.tool == "fib":
			st = self.fibstyle	# the set's own look, else the bar's
			it = FibShape(p, p, self.fiblevels, st.get("color", self.color), st.get("width", self.width),
				diagonal=self.fibdiagonal, dash=st.get("dash", self.dash), size=st.get("size", self.textsize),
				from2=self.fibfrom2, labelat=st.get("labelat", "right"), style=st.get("style", FibShape.STYLE),
				label=st.get("label", ""))
			it.setlive(True)
			return it
		if self.tool == "trade":
			return TradeShape([p, p, p])
		d = {"size": self.textsize}
		d.update(self.presets.get("text") or {})
		it = TextShape(p, "", d.pop("color", self.color), d.pop("size"), **d)
		it.new = True
		self.additem(it)
		it.startedit()
		self.drawn()
		return None

	def follow(self, ev, tr, place, until, placeend=True):
		"""the point being placed follows the mouse: place(viewport point,
		straight) for each move or key that changes it (see Track), until
		an event until(ev) holds, placed there too (unless placeend is
		False and it is a release); that event, or None when the drawing
		was dropped"""
		while not until(ev):
			if self.dropped(ev):
				return None
			if tr.see(ev):
				place(tr.at, tr.straight())
			ev = yield
		tr.see(ev)
		if placeend or ev.type() in gesture.PRESSES:
			place(tr.at, tr.straight())
		return ev

	def lastclick(self, ev):
		"""after the press ev that placed the last point: True when it is (or
		turns out to be) a double click, False when none comes in time,
		AGAIN for a press that is not one (for a gesture of its own)"""
		end = time.monotonic() + QApplication.doubleClickInterval() / 1000
		while not gesture.isdouble(ev):
			ev = yield gesture.Wait((end - time.monotonic()) * 1000)
			if ev is gesture.TIMEOUT:
				return False
			if gesture.ispress(ev) and not gesture.isdouble(ev):
				return gesture.AGAIN
		return True	# its release goes as with no gesture: nothing

	def drawtwo(self, ev, it):
		"""a line, arrow, circle or rectangle, drawn as fibs: a drag from the
		first point to the second, or a click at each, the second following
		the mouse till then; a double click on the second extends it (see
		endshape)"""
		tr = gesture.Track(ev)
		press = tr.at
		self.drawstep = "drag"
		ev = yield
		ev = yield from self.follow(ev, tr, self.drawto, gesture.letgo)
		if ev is None:
			return
		if not self.isclick(press, tr.at) and not it.small():
			self.endshape(False)	# dragged to the second point
			return
		self.drawstep = "p2"	# a click at the first point: then a click at the second
		ev = yield
		ev = yield from self.follow(ev, tr, self.drawto, gesture.ispress)
		if ev is None:
			return
		self.drawstep = "done"
		r = yield from self.lastclick(ev)
		self.endshape(r is True)
		return r

	def drawfib(self, ev, it):
		"""a fib: a drag from its first point to its second, or a click at
		each; then a click where its lines end, a double click there taking
		them to the right edge"""
		tr = gesture.Track(ev)
		press = tr.at
		def toend(at, _):
			it.setend(self.snap(self.scenept(at)))
		def toright(at, _):
			it.setright(self.snap(self.scenept(at)).x())
		self.drawstep = "drag"
		ev = yield
		ev = yield from self.follow(ev, tr, toend, gesture.letgo)
		if ev is None:
			return
		if self.isclick(press, tr.at) or it.small():
			self.drawstep = "p2"	# clicked the first point: then click the second
			ev = yield
			ev = yield from self.follow(ev, tr, toend, gesture.ispress)
			if ev is None:
				return
		self.drawstep = "right"
		ev = yield
		ev = yield from self.follow(ev, tr, toright, gesture.ispress)
		if ev is None:
			return
		self.drawstep = "done"
		r = yield from self.lastclick(ev)
		self.endfib(r is True)
		return r

	def drawtrade(self, ev, it):
		"""a position: a click at the entry, one at the stop, one at the
		target, each following the mouse till then"""
		tr = gesture.Track(ev)
		for i, step in ((1, "stop"), (2, "target")):
			it.step = self.drawstep = step
			def place(at, _, i=i):
				it.setpoint(i, self.snap(self.scenept(at)))
			ev = yield
			ev = yield from self.follow(ev, tr, place, gesture.ispress)
			if ev is None:
				return
		it.step = None
		self.drawing = None
		if it.small():
			self.scene().removeItem(it)
		else:
			self.pushadd(it)
			self.drawn()
		yield from self.holdon(ev)

	def drawpencil(self, ev, it):
		"""a free line, along the drag"""
		tr = gesture.Track(ev)
		ev = yield
		ev = yield from self.follow(ev, tr, lambda at, _: it.setend(self.scenept(at)), gesture.letgo)
		if ev is None:
			return
		self.drawing = None
		if it.small():
			self.scene().removeItem(it)
		else:
			self.pushadd(it)
			self.drawn()

	def copygesture(self, ev):
		"""a cmd-click on a drawing: a copy of it, selected, follows the
		mouse till let go; kept where it was let go, one undo step, dropped
		if it wasn't moved. The copy is this image's own (no owner)"""
		ctrl = ev.modifiers() & Qt.KeyboardModifier.ControlModifier
		if self.tool != "select" or not gesture.isfirst(ev) or not ctrl or self.pixitem is None:
			return False
		it = self.shapeat(gesture.at(ev))
		c = fromdict(it.todict()) if it is not None else None
		if c is None:
			return False
		if self.hidden:
			self.setdrawingsshown(True)
		self.scene().clearSelection()
		self.additem(c)
		c.setSelected(True)
		start, pos = self.mapToScene(gesture.at(ev)), c.pos()
		self.copying = c
		try:
			while not gesture.letgo(ev):
				ev = yield
				if gesture.ismove(ev):
					c.setPos(pos + self.mapToScene(gesture.at(ev)) - start)
					self.viewport().update()
		finally:
			self.copying = None
		if c.pos() == pos:
			self.scene().removeItem(c)
		else:
			self.pushadd(c, "Copy")
		self.viewport().update()

	def shiftgesture(self, ev):
		"""a shift-click on a drawing not selected adds it to those selected
		(on one selected, a drag reshapes it straight: see reshapegesture)"""
		shift = ev.modifiers() & Qt.KeyboardModifier.ShiftModifier
		if self.tool != "select" or not gesture.isfirst(ev) or not shift or self.pixitem is None:
			return False
		it = self.shapeat(gesture.at(ev))
		if it is None or it.isSelected():
			return False
		it.setSelected(True)
		yield from self.holdon(ev)

	def reshapegesture(self, ev):
		"""a drag near a point of a drawing reshapes it there, selected or
		not (it doesn't move it all); shift or space keep it straight. A
		click there that moved nothing picks the drawing under it"""
		if self.tool != "select" or not gesture.isfirst(ev) or self.pixitem is None:
			return False
		at = gesture.at(ev)
		h = self.handleat(at, grab=True)
		if h is None:
			return False
		cycle = self.nextunder(at)
		it, i = h[0], h[1]
		keepx = h[2] if len(h) > 2 else None	# a level taken by its line: only up or down
		if not it.isSelected():
			self.scene().clearSelection()
			it.setSelected(True)
		start = it.geom()
		tr = gesture.Track(ev)
		def place(at, straight):
			q = self.snap(self.scenept(at))
			if keepx is not None:
				q.setX(keepx)
			it.movehandle(i, q, start, straight)
			self.viewport().update()
		self.reshaping = it
		try:
			ev = yield
			ev = yield from self.follow(ev, tr, place, gesture.letgo, False)	# let go, it stays where dragged
		finally:
			self.reshaping = None
		if ev is None:	# dropped: as it was
			it.setgeom(start)
		elif it.geom() != start:
			self.undo.push(GeomCmd(it, start, it.geom()))
		else:
			self.cyclenext(cycle, tr.at)
		self.viewport().update()

	def selectgesture(self, ev):
		"""the select tool, elsewhere: what QGraphicsView does (select and
		move drawings, drag the image), one undo step for what was moved; a
		click again on drawings overlapping picks the one under; the button
		held still on a text box selected writes in it"""
		if self.tool != "select" or not gesture.isfirst(ev):
			return False
		at = gesture.at(ev)
		cycle = self.nextunder(at)
		text = self.textat(at)
		hold = time.monotonic() + TEXTHOLDMS / 1000 if text is not None else None
		QGraphicsView.mousePressEvent(self, ev)
		pressed = {it: it.pos() for it in self.scene().selectedItems()}
		last = at
		self.moving = bool(pressed)
		bounce = not pressed and self.itemAt(at) in (None, self.pixitem)	# the image dragged (see overdrag)
		try:
			while not gesture.letgo(ev):
				ev = yield (gesture.Wait((hold - time.monotonic()) * 1000) if hold is not None else None)
				if ev is gesture.TIMEOUT:	# held still on the text: write in it, there; the drag moves nothing
					hold = None
					if (last - text[0]).manhattanLength() <= self.CYCLESLACK:
						text[1].startedit(text[1].mapFromScene(self.mapToScene(text[0])))
						pressed, cycle = {}, None
					continue
				if gesture.ismove(ev):
					last = gesture.at(ev)
					QGraphicsView.mouseMoveEvent(self, ev)
					if bounce:
						self.overdrag(last - at)
					if self.scene().selectedItems():
						self.viewport().update()	# the handles go with what is dragged
			if gesture.isrelease(ev):
				QGraphicsView.mouseReleaseEvent(self, ev)
				last = gesture.at(ev)
		finally:
			self.moving = False
			if self.over is not None:
				self.springtimer.start()	# let go: back at once
		self.setcursor()	# the hand drag puts its own back
		self.setcross(self.crossat(last, Qt.MouseButton.NoButton))
		moves = [(it, old, it.pos()) for it, old in pressed.items() if it.pos() != old]
		if moves:
			self.undo.push(MoveCmd(moves))
		else:
			self.cyclenext(cycle, last)

	def mousePressEvent(self, ev):
		super().mousePressEvent(ev)	# what no gesture took: other buttons

	def mouseMoveEvent(self, ev):
		"""the mouse moved with no gesture going on: the cursor says what a
		press there does, the crosshair follows"""
		self.mouseat = ev.position().toPoint()
		super().mouseMoveEvent(ev)
		if self.tool == "select" and ev.buttons() == Qt.MouseButton.NoButton:
			h = self.handleat(ev.position().toPoint(), grab=True)
			if h is not None:	# what a drag from here does
				self.viewport().setCursor(Qt.CursorShape.SizeVerCursor if len(h) > 2 else Qt.CursorShape.SizeAllCursor)
			else:
				self.setcursor()
		self.setcross(self.crossat(ev.position().toPoint(), ev.buttons()))
		if ev.buttons() == Qt.MouseButton.NoButton:
			self.pointedat()
		if self.hoverfn is not None and ev.buttons() == Qt.MouseButton.NoButton:
			self.hoverfn(ev)

	def pointedat(self):
		"""the mouse is on it, no gesture going on: in the active window it
		takes the focus, as acme's point to type: the chart pointed at is
		the current one, the keys go to it, its border says so (inputframe).
		Not from a box being typed in, nor with a menu or dialog up"""
		if self.hasFocus() or not self.window().isActiveWindow() or not typingfree():
			return
		self.setFocus(Qt.FocusReason.MouseFocusReason)

	# ---- handles: the points of a drawing selected that can be dragged to reshape it ----
	def handleat(self, at, grab=False):
		"""(item, handle number) of the handle at viewport point at, or None.
		With grab (a press), also within GRAB pixels of a point of any
		drawing, the selected ones first, or on a level of a position:
		(item, handle number, the x the point keeps)"""
		if self.tool != "select" or self.pixitem is None:
			return None
		sel = [it for it in self.scene().selectedItems() if hasattr(it, "handles")]
		def nearest(items, reach):
			best = None
			for it in items:
				for i, h in enumerate(it.handles()):
					v = self.mapFromScene(h)
					d = max(abs(v.x() - at.x()), abs(v.y() - at.y()))
					if d <= reach and (best is None or d < best[0]):
						best = (d, it, i)
			return best[1:] if best else None
		h = nearest(sel, HANDLE)
		if h is not None or not grab:
			return h
		others = [it for it in self.scene().items() if hasattr(it, "handles") and it.isVisible()
			and it not in sel and it.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable]
		h = nearest(sel, GRAB) or nearest(others, GRAB)
		if h is not None:
			it, i = h
			if hasattr(it, "levelat") and i in (1, 2):	# near the stop or target of a position: its level, up or down
				return it, i, it.handles()[i].x()
			return h
		q = self.mapToScene(at)
		s = self.transform().m11() or 1
		for it in sel + others:	# the line of a level of a position
			if hasattr(it, "levelat"):
				i = it.levelat(q, GRAB / s)
				if i is not None:
					return it, i, it.handles()[i].x()
		return None

	def drawhandles(self, painter):
		items = [it for it in self.scene().selectedItems() if hasattr(it, "handles")]
		if not items or self.tool != "select":
			return
		painter.save()
		painter.resetTransform()	# in pixels, whatever the zoom
		painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
		painter.setPen(QPen(QColor(look.ACCENT), 1))
		painter.setBrush(QColor(255, 255, 255))
		s = HANDLE - 1
		for it in items:
			for h in it.handles():
				v = self.mapFromScene(h)
				painter.drawRect(QRect(v.x() - s // 2, v.y() - s // 2, s, s))
		painter.restore()

	# ---- copying ----
	def renderimage(self):
		"""the image with its drawings, at the image's size, or None"""
		if self.pixitem is None:
			return None
		self.commitedit()
		r = self.sceneRect()
		img = QImage(int(r.width()), int(r.height()), QImage.Format.Format_ARGB32)
		img.fill(Qt.GlobalColor.white)
		sel = self.scene().selectedItems()
		for it in sel:	# without the selection handles
			it.setSelected(False)
		p = QPainter(img)
		p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
		self.scene().render(p, QRectF(img.rect()), r)
		p.end()
		for it in sel:
			it.setSelected(True)
		return self.renderfn(img) if self.renderfn is not None else img

	def copyimage(self):
		"""put the image, with its drawings, on the clipboard, to paste it
		in other programs"""
		img = self.renderimage()
		if img is None:
			return False
		QApplication.clipboard().setImage(img)
		return True

	def exportimage(self):
		"""the file to show in the system's viewer: the image itself when
		nothing is drawn on it, else a PNG of it with its drawings, at its
		size, made in a temporary folder and named after it"""
		if self.pixitem is None:
			return None
		if not any(it.isVisible() for it in self.shapes()):
			return self.path
		d = os.path.join(tempfile.gettempdir(), "drawn-images")
		os.makedirs(d, exist_ok=True)
		name = os.path.splitext(os.path.basename(self.path))[0] or "image"
		out = os.path.join(d, name + ".png")
		if not self.renderimage().save(out, "PNG"):
			return None
		return out

	def osview(self):
		"""open what is shown, drawings included, in the system's viewer
		(Preview on macOS); False when there is no image"""
		p = self.exportimage()
		if p is None:
			return False
		openfile(p)
		return True

	# ---- scaling a panel ----
	# Captures with two charts side by side: pick the x that splits them,
	# then a y in one of them (near its time axis): below it that chart is
	# kept as it is (its times). Then drag that chart up or down to put one
	# of its prices on the level it has in the other chart (a line across the
	# whole image shows it), and scale it with the wheel, or dragging with
	# shift, keeping that price where it is. Drag again to move it, from
	# another price if need be. A double click ends, calling done with the
	# image made.
	def startscale(self, done):
		"""start scaling a panel; done(img, factor, side) is called on the
		double click that ends it, and should call endscale(keep)"""
		if self.pixitem is None:
			return False
		if self.cropper is not None:
			self.endcrop()
		self.canceldrawing()
		self.settool("select")
		self.setDragMode(QGraphicsView.DragMode.NoDrag)
		self.scaler = {"step": "split", "x": None, "y": None, "side": None, "a": 1.0, "b": 0.0,
			"anchor": None, "drag": None, "at": None, "orig": self.pixitem.pixmap().toImage(), "done": done}
		self.setcursor()
		self.hint.emit("Click where the two charts meet (Esc cancels)")
		gesture.router().begin(self, self.modegesture(lambda: self.scaler is not None, self.scaleevent), wheel=True)
		return True

	def scalemap(self):
		"""(a, b): the chart's rows above the base go from source y to a*y + b"""
		return self.scaler["a"], self.scaler["b"]

	def anchorat(self):
		"""where the price kept in place is now, or None"""
		sc = self.scaler
		return None if sc["anchor"] is None else sc["a"] * sc["anchor"] + sc["b"]

	def scaleby(self, k):
		"""scale the chart by k, keeping the anchor where it is"""
		sc = self.scaler
		t = self.anchorat()
		if t is None:
			t = sc["y"]	# no price picked yet: about the base
			sc["anchor"] = (t - sc["b"]) / sc["a"]
		a = min(max(sc["a"] * k, 0.2), 5.0)
		sc["b"] = t - a * sc["anchor"]
		sc["a"] = a
		self.showscaled()

	def showscaled(self):
		sc = self.scaler
		self.pixitem.setPixmap(QPixmap.fromImage(self.scaledimage()))
		self.hint.emit(f"Vertical scale ×{sc['a']:.3f}: drag to move, wheel or shift drag to scale, "
			"double click when done")
		self.viewport().update()

	def scalepress(self, ev):
		sc = self.scaler
		if ev.button() == Qt.MouseButton.RightButton:
			self.cancelscale()
			return
		if ev.button() != Qt.MouseButton.LeftButton:
			return
		p = self.clamp(self.mapToScene(ev.position().toPoint()))
		r = self.sceneRect()
		if sc["step"] == "split":
			sc["x"] = round(p.x())
			sc["step"] = "base"
			self.hint.emit("Click on the chart to scale, near its time axis: below that it stays as it is")
		elif sc["step"] == "base":
			if sc["x"] <= r.left() + 1 or sc["x"] >= r.right() - 1:
				sc["side"] = "all"	# no split: the whole image
			else:
				sc["side"] = "left" if p.x() < sc["x"] else "right"
			sc["y"] = round(p.y())
			sc["step"] = "drag"
			self.hint.emit("Drag a price of this chart to its level in the other one, then scale it with "
				"the wheel or a shift drag; double click when done")
		elif sc["step"] == "drag" and self.inside(p):
			shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
			if not shift:	# the price under the press is the one kept in place from now on
				sc["anchor"] = (p.y() - sc["b"]) / sc["a"]
			sc["drag"] = ("scale" if shift else "move", p.y(), sc["a"], sc["b"])
		self.viewport().update()

	def inside(self, p):
		"""p is in the panel being scaled"""
		sc = self.scaler
		if sc["side"] == "left":
			return p.x() < sc["x"]
		if sc["side"] == "right":
			return p.x() >= sc["x"]
		return True

	def scalemove(self, ev):
		sc = self.scaler
		sc["at"] = self.clamp(self.mapToScene(ev.position().toPoint()))
		if sc["step"] == "drag" and sc["drag"] is not None:
			kind, y0, a0, b0 = sc["drag"]
			dy = sc["at"].y() - y0
			if kind == "move":
				sc["a"], sc["b"] = a0, b0 + dy
				self.showscaled()
			else:	# up stretches, down shrinks: 1% a pixel of the view
				sc["a"], sc["b"] = a0, b0
				self.scaleby(1.01 ** (-dy * self.transform().m22()))
			return
		self.viewport().update()

	def scalerelease(self, ev):
		if self.scaler["drag"] is not None:
			self.scaler["drag"] = None
			self.viewport().update()

	def scalewheel(self, ev):
		"""the wheel scales the chart, about the price kept in place"""
		d = ev.angleDelta().y() or ev.pixelDelta().y()
		if d:
			self.scaleby(1.0005 ** d)	# a notch (120) is 6%
		ev.accept()

	def scaledouble(self):
		"""the double click that ends scaling"""
		sc = self.scaler
		if sc["step"] != "drag":
			return
		sc["drag"] = None
		a, b = self.scalemap()
		if abs(a - 1) < 0.001 and abs(b) < 0.5:
			self.endscale(False)	# nothing done
			return
		sc["step"] = "ask"
		img = self.scaledimage()
		QTimer.singleShot(0, lambda: sc["done"](img, a, sc["side"]))	# after the click

	def scaledimage(self):
		"""the original image with the panel above the base mapped as
		scalemap says, what is left empty filled with its background"""
		sc = self.scaler
		src = sc["orig"]
		img = src.copy()
		w, base = src.width(), sc["y"]
		a, b = self.scalemap()
		x0, x1 = {"left": (0, sc["x"]), "right": (sc["x"], w), "all": (0, w)}[sc["side"]]
		if x1 <= x0 or base <= 0:
			return img
		# source rows [0, base) land on [b, a*base + b), cut to [0, base)
		t0, t1 = max(b, 0.0), min(a * base + b, float(base))
		p = QPainter(img)
		p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
		p.fillRect(QRect(x0, 0, x1 - x0, base), src.pixelColor(min(x0 + 2, w - 1), 0))
		if t1 > t0:
			s0, s1 = (t0 - b) / a, (t1 - b) / a
			p.drawImage(QRectF(x0, t0, x1 - x0, t1 - t0), src, QRectF(x0, s0, x1 - x0, s1 - s0))
		p.end()
		return img

	def scaledrawing(self, data=None):
		"""the drawings (as saved; those shown when data is None) with the
		points on the panel scaled, above its base, mapped as the image was"""
		sc = self.scaler
		data = self.drawingdata() if data is None else data
		if sc is None or not data:
			return data
		return mapdrawing(data, sc["side"], sc["x"], sc["y"], *self.scalemap())

	def endscale(self, keep):
		"""end scaling: keep the image scaled, or put the original back"""
		sc, self.scaler = self.scaler, None
		gesture.router().cancel(self)
		if sc is not None and not keep and self.pixitem is not None:
			self.pixitem.setPixmap(QPixmap.fromImage(sc["orig"]))
		self.settool(self.tool)
		self.hint.emit("")
		self.viewport().update()

	def cancelscale(self):
		if self.scaler is not None and self.scaler["step"] != "ask":
			self.endscale(False)

	def drawscaler(self, painter):
		sc = self.scaler
		r = self.sceneRect()
		painter.save()
		pen = QPen(QColor(look.ACCENT), 2)
		pen.setCosmetic(True)
		pen.setStyle(Qt.PenStyle.DashLine)
		painter.setPen(pen)
		at = sc["at"]
		x = sc["x"] if sc["x"] is not None else (at.x() if at is not None else None)
		if x is not None:
			painter.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
		y = sc["y"] if sc["y"] is not None else (at.y() if at is not None and sc["step"] == "base" else None)
		if y is not None:
			if sc["side"] == "left" or (sc["side"] is None and at is not None and at.x() < x):
				x0, x1 = r.left(), x
			elif sc["side"] == "all":
				x0, x1 = r.left(), r.right()
			else:
				x0, x1 = x, r.right()
			painter.drawLine(QPointF(x0, y), QPointF(x1, y))
		if sc["step"] == "drag" and at is not None:
			# a line across the whole image, at the price kept in place while
			# dragging or scaling, else at the mouse: to compare with the other chart.
			# White in difference mode shows on light and dark charts, among their lines.
			painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
			guide = QPen(QColor(255, 255, 255), 1)
			guide.setCosmetic(True)
			painter.setPen(guide)
			t = self.anchorat()
			gy = t if sc["drag"] is not None and t is not None else at.y()
			painter.drawLine(QPointF(r.left(), gy), QPointF(r.right(), gy))
		painter.restore()

	# ---- cropping the image ----
	# Drag a rectangle on the image: what is outside it is cut. Drag its
	# edges or corners to change it, inside it to move it, outside it for
	# a new one. A double click or Return ends, calling done with the
	# rectangle (in image pixels); Esc or the right button cancel.
	def startcrop(self, done):
		"""start cropping the image; done(rect) is called on the double click
		or Return that ends it, and should call endcrop()"""
		if self.pixitem is None:
			return False
		self.cancelscale()
		self.canceldrawing()
		self.settool("select")
		self.setDragMode(QGraphicsView.DragMode.NoDrag)
		self.cropper = {"rect": None, "drag": None, "done": done}
		self.setcursor()
		self.hint.emit("Drag the rectangle to keep (Esc cancels)")
		gesture.router().begin(self, self.modegesture(lambda: self.cropper is not None, self.cropevent))
		return True

	def croprect(self):
		"""the rectangle to keep, in image pixels, or None"""
		r = self.cropper["rect"]
		return None if r is None else r.normalized().toAlignedRect().intersected(self.sceneRect().toAlignedRect())

	def cropedges(self, p):
		"""the edges of the rectangle near scene point p ("l", "t", "r", "b"),
		"move" inside it, or "" (a new rectangle)"""
		r = self.cropper["rect"]
		if r is None:
			return ""
		r = r.normalized()
		d = CROPREACH / self.transform().m11()
		inx = r.left() - d <= p.x() <= r.right() + d
		iny = r.top() - d <= p.y() <= r.bottom() + d
		e = ""
		if iny and abs(p.x() - r.left()) <= d:
			e += "l"
		elif iny and abs(p.x() - r.right()) <= d:
			e += "r"
		if inx and abs(p.y() - r.top()) <= d:
			e += "t"
		elif inx and abs(p.y() - r.bottom()) <= d:
			e += "b"
		if not e and r.contains(p):
			e = "move"
		return e

	def croppress(self, ev):
		cr = self.cropper
		if ev.button() == Qt.MouseButton.RightButton:
			self.endcrop()
			return
		if ev.button() != Qt.MouseButton.LeftButton:
			return
		p = self.clamp(self.mapToScene(ev.position().toPoint()))
		e = self.cropedges(p)
		if not e:
			cr["rect"] = QRectF(p, p)
			e = "rb"
		cr["drag"] = (e, p, cr["rect"].normalized())
		self.viewport().update()

	def cropmove(self, ev):
		cr = self.cropper
		p = self.clamp(self.mapToScene(ev.position().toPoint()))
		if cr["drag"] is None:
			e = self.cropedges(p)
			self.viewport().setCursor(CROPCURSORS[e] if e in CROPCURSORS else pointcursor())
			return
		e, p0, r0 = cr["drag"]
		r = QRectF(r0)
		if e == "move":
			s = self.sceneRect()
			dx = min(max(p.x() - p0.x(), s.left() - r0.left()), s.right() - r0.right())
			dy = min(max(p.y() - p0.y(), s.top() - r0.top()), s.bottom() - r0.bottom())
			r.translate(dx, dy)
		else:
			if "l" in e:
				r.setLeft(p.x())
			if "r" in e:
				r.setRight(p.x())
			if "t" in e:
				r.setTop(p.y())
			if "b" in e:
				r.setBottom(p.y())
		cr["rect"] = r
		k = self.croprect()
		self.hint.emit(f"Keep {k.width()}×{k.height()} of {self.sceneRect().width():.0f}×"
			f"{self.sceneRect().height():.0f}: drag its edges to change it, double click or Return when done")
		self.viewport().update()

	def croprelease(self, ev):
		cr = self.cropper
		if cr["drag"] is None:
			return
		cr["drag"] = None
		r = cr["rect"].normalized()
		if r.width() < CROPMIN or r.height() < CROPMIN:	# a click: no rectangle
			cr["rect"] = None
		else:
			cr["rect"] = r
		self.viewport().update()

	def cropdone(self):
		"""the double click or Return that ends cropping"""
		cr = self.cropper
		r = self.croprect() if cr["rect"] is not None else None
		if r is None or r == self.sceneRect().toAlignedRect():
			self.endcrop()	# nothing to cut
			return
		cr["drag"] = None
		QTimer.singleShot(0, lambda: cr["done"](r))	# after the click

	def endcrop(self):
		"""end cropping (the window has replaced the image, or not)"""
		self.cropper = None
		gesture.router().cancel(self)
		self.settool(self.tool)
		self.hint.emit("")
		self.viewport().update()

	def drawcropper(self, painter):
		r = self.cropper["rect"]
		if r is None:
			return
		r = r.normalized()
		painter.save()
		outside = QPainterPath()
		outside.addRect(self.sceneRect())
		inside = QPainterPath()
		inside.addRect(r)
		painter.fillPath(outside.subtracted(inside), QColor(0, 0, 0, 110))	# what is cut, dimmed
		pen = QPen(QColor(look.ACCENT), 2)
		pen.setCosmetic(True)
		pen.setStyle(Qt.PenStyle.DashLine)
		painter.setPen(pen)
		painter.drawRect(r)
		painter.restore()

	# ---- picking drawings, points and spans, for a note, say ----
	def startpick(self, done, hint="Click the drawings or points, drag across times; double click or Return ends, Esc drops"):
		"""pick drawings, points and spans of the image: a click on a
		drawing picks it (again: drops it), elsewhere a point (on a point
		picked: drops it), a drag across a span of x. A double click or
		Return ends it and calls done(items, points, spans), points as
		QPointF and spans as (x0, x1) in the scene; Esc or the right
		button drop it. Whether it started"""
		if self.pixitem is None:
			return False
		self.cancelscale()
		if self.cropper is not None:
			self.endcrop()
		self.canceldrawing()
		self.commitedit()
		self.settool("select")
		self.scene().clearSelection()
		self.setDragMode(QGraphicsView.DragMode.NoDrag)
		self.picker = {"items": [], "points": [], "spans": [], "press": None, "at": None, "last": None, "done": done}
		self.setcursor()
		self.hint.emit(hint)
		gesture.router().begin(self, self.modegesture(lambda: self.picker is not None, self.pickevent))
		return True

	def endpick(self, keep):
		"""end picking: done is called with what was picked, if keep"""
		pk, self.picker = self.picker, None
		if pk is None:
			return
		gesture.router().cancel(self)
		self.settool(self.tool)
		self.hint.emit("")
		self.viewport().update()
		if keep:
			QTimer.singleShot(0, lambda: pk["done"](pk["items"], pk["points"], pk["spans"]))	# after the click

	def modegesture(self, live, handle):
		"""a mode of the view (picking, scaling, cropping) as one gesture:
		each event goes to handle(ev), which says whether it took it, while
		live() holds; ended from elsewhere, the next event goes on"""
		ev = yield
		while live():
			if ev is gesture.TIMEOUT:
				taken = True
			else:
				taken = handle(ev)
			if not live():
				return
			ev = yield (None if taken else gesture.PASS)
		return gesture.AGAIN

	def pickevent(self, ev):
		"""an event while picking: a click on a drawing or a point picks it,
		a drag picks a span; a double click or Return ends it, Esc or the
		right button drop it"""
		K = Qt.Key
		if gesture.isdouble(ev):
			self.endpick(True)
		elif gesture.ispress(ev, Qt.MouseButton.RightButton) or gesture.iskey(ev, K.Key_Escape):
			self.endpick(False)
		elif gesture.ispress(ev):
			self.pickpress(ev)
		elif gesture.ismove(ev):
			self.pickmove(ev)
			self.setcross(self.crossat(ev.position().toPoint(), ev.buttons()))
		elif gesture.isrelease(ev):
			self.pickrelease(ev)
		elif gesture.iskey(ev, K.Key_Return, K.Key_Enter):
			self.endpick(True)
		else:
			return False
		return True

	def scaleevent(self, ev):
		"""an event while scaling a panel (see startscale)"""
		t = ev.type()
		if gesture.isdouble(ev):
			self.scaledouble()
		elif t == QEvent.Type.MouseButtonPress:
			self.scalepress(ev)
		elif gesture.ismove(ev):
			self.scalemove(ev)
		elif t == QEvent.Type.MouseButtonRelease:
			self.scalerelease(ev)
		elif t == QEvent.Type.Wheel and self.scaler["step"] == "drag":
			self.scalewheel(ev)
		elif gesture.iskey(ev, Qt.Key.Key_Escape):
			self.cancelscale()
		else:
			return False
		return True

	def cropevent(self, ev):
		"""an event while cropping the image (see startcrop)"""
		t = ev.type()
		K = Qt.Key
		if gesture.isdouble(ev) or gesture.iskey(ev, K.Key_Return, K.Key_Enter):
			self.cropdone()
		elif t == QEvent.Type.MouseButtonPress:
			self.croppress(ev)
		elif gesture.ismove(ev):
			self.cropmove(ev)
		elif t == QEvent.Type.MouseButtonRelease:
			self.croprelease(ev)
		elif gesture.iskey(ev, K.Key_Escape):
			self.endcrop()
		else:
			return False
		return True

	def pickpress(self, ev):
		if ev.button() == Qt.MouseButton.LeftButton:
			self.picker["press"] = ev.position().toPoint()
			self.picker["at"] = self.picker["press"]

	def pickmove(self, ev):
		pk = self.picker
		if pk["press"] is not None:
			pk["at"] = ev.position().toPoint()
			self.viewport().update()

	def pickrelease(self, ev):
		pk = self.picker
		at, pk["press"] = pk["press"], None
		if at is None:
			return
		end = ev.position().toPoint()
		if abs(end.x() - at.x()) > PICKDRAG:
			a, b = self.mapToScene(at).x(), self.mapToScene(end).x()
			pk["spans"].append((min(a, b), max(a, b)))
			pk["last"] = None
		else:
			self.pickat(at)
		self.viewport().update()

	def pickat(self, at):
		"""a click at viewport point at while picking: the drawing there
		picked, or dropped if it was; else the point there, or dropped.
		Clicked again at the same place (PICKREACH), what that click
		picked is dropped and the next one there picked instead: the
		drawing under it, then the point (see pickables), then none"""
		pk = self.picker
		last, pk["last"] = pk.get("last"), None
		if last is not None and (at - last[0]).manhattanLength() <= PICKREACH:
			_, got, i, added = last
			self.unpick(added)
			for k in range(i + 1, len(got)):	# the next not picked yet
				if not self.picked(got[k]):
					pk["last"] = (QPoint(at), got, k, self.pick(got[k], at))
					return
			return
		got = self.pickables(at)
		if not got:
			return
		near = [q for q in pk["points"] if (self.mapFromScene(q) - at).manhattanLength() <= PICKREACH]
		if got[0] is not None and self.picked(got[0]):
			pk["items"].remove(got[0])
		elif got[0] is None and near:
			pk["points"].remove(near[0])
		else:
			pk["last"] = (QPoint(at), got, 0, self.pick(got[0], at))

	def pickables(self, at):
		"""what a click at viewport point at can pick: the drawings there,
		the one whose point is there first, then those under it, top
		down, then None for the point itself (when on the image)"""
		shapes = set(self.shapes())
		got = [it for it in self.items(at) if it in shapes]
		first = self.shapeat(at)
		if first is not None:
			got = [first] + [it for it in got if it is not first]
		if self.sceneRect().contains(self.mapToScene(at)):
			got.append(None)
		return got

	def picked(self, it):
		"""whether drawing it is picked (None, a point: never taken as)"""
		return it is not None and it in self.picker["items"]

	def pick(self, it, at):
		"""pick drawing it, or, for None, the point at viewport point at
		(where the magnet takes it): what was added"""
		pk = self.picker
		if it is not None:
			pk["items"].append(it)
			return it
		q = self.snap(self.mapToScene(at))
		pk["points"].append(q)
		return q

	def unpick(self, added):
		"""drop what pick added"""
		pk = self.picker
		for k in ("items", "points"):
			if any(x is added for x in pk[k]):
				pk[k] = [x for x in pk[k] if x is not added]

	def drawpicker(self, painter):
		pk = self.picker
		painter.save()
		pen = QPen(PICKCOLOR, 2)
		pen.setCosmetic(True)
		painter.setPen(pen)
		painter.setBrush(Qt.BrushStyle.NoBrush)
		for it in pk["items"]:
			painter.drawRect(it.sceneBoundingRect().adjusted(-3, -3, 3, 3))
		r = self.sceneRect()
		band = QColor(PICKCOLOR)
		band.setAlpha(50)
		spans = list(pk["spans"])
		if pk["press"] is not None and abs(pk["at"].x() - pk["press"].x()) > PICKDRAG:
			a, b = self.mapToScene(pk["press"]).x(), self.mapToScene(pk["at"]).x()
			spans.append((min(a, b), max(a, b)))
		for a, b in spans:
			painter.fillRect(QRectF(a, r.top(), b - a, r.height()), band)
		k = 6 / max(self.transform().m11(), 1e-6)	# a dot of 6 pixels of the screen
		painter.setBrush(PICKCOLOR)
		for q in pk["points"]:
			painter.drawEllipse(q, k, k)
		painter.restore()

	# ---- crosshair ----
	def setcrosshair(self, on):
		self.crosshair = bool(on)
		self.setcursor()
		self.setcross(self.crossat() if on else None)
		self.crosschanged.emit(self.crosshair)

	def crossat(self, at=None, buttons=None):
		"""where the crosshair goes for the mouse at viewport point at (where
		the mouse is), or None: off, out of the image, or while editing
		(drawing, dragging, writing a text)"""
		if not self.crosshair or self.pixitem is None or self.drawing is not None:
			return None
		if at is None:
			at = self.viewport().mapFromGlobal(QCursor.pos())
			if not self.viewport().rect().contains(at):
				return None
		if buttons is None:
			buttons = QApplication.mouseButtons()
		if buttons != Qt.MouseButton.NoButton:
			return None
		f = self.scene().focusItem()
		if isinstance(f, TextShape) and f.editing():
			return None
		p = self.mapToScene(at)
		if not self.sceneRect().contains(p):
			return None
		if self.crossxfn is not None:
			p.setX(self.crossxfn(p.x()))
		return QPointF(p)

	def drawshade(self, painter):
		"""the app's shaded rects (see shadefn), as a shadow behind what
		the image shows"""
		rs = self.shadefn() if self.shadefn is not None else []
		if not rs:
			return
		painter.save()
		painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
		for r in rs:
			painter.fillRect(r, self.SHADE)
		painter.restore()

	def setcross(self, p):
		if p == self.cross:
			return
		old, self.cross = self.cross, p
		for q in (old, p):	# repaint just the lines
			if q is not None:
				v = self.mapFromScene(q)
				w = self.viewport().rect()
				self.viewport().update(QRect(w.left(), v.y() - 2, w.width(), 5))
				self.viewport().update(QRect(v.x() - 2, w.top(), 5, w.height()))
				for r, _ in self.crosstags(q):	# and its tags on the axes
					self.viewport().update(self.mapFromScene(r).boundingRect().adjusted(-3, -3, 3, 3))
				for r, *_ in self.moretags(q):	# and the app's
					self.viewport().update(self.mapFromScene(r).boundingRect().adjusted(-3, -3, 3, 3))

	SHADE = QColor(222, 222, 232)	# multiplied over the image: its white goes grey, its black stays

	def drawForeground(self, painter, rect):
		super().drawForeground(painter, rect)
		if self.notice is not None:
			self.drawnotice(painter)
			return
		self.drawshade(painter)
		self.drawhandles(painter)
		if self.picker is not None:
			self.drawpicker(painter)
		if self.scaler is not None:
			self.drawscaler(painter)
			return
		if self.cropper is not None:
			self.drawcropper(painter)
			return
		p = self.cross
		if p is None:
			return
		r = self.sceneRect()
		painter.save()
		# white lines in difference mode show on light and dark charts alike
		painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
		pen = QPen(QColor(255, 255, 255, 200), 1)
		pen.setCosmetic(True)
		pen.setStyle(Qt.PenStyle.DashLine)
		painter.setPen(pen)
		painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
		painter.drawLine(QPointF(r.left(), p.y()), QPointF(r.right(), p.y()))
		painter.drawLine(QPointF(p.x(), r.top()), QPointF(p.x(), r.bottom()))
		painter.restore()
		self.drawcrosstags(painter, p)
		self.drawmoretags(painter, p)
		if self.overfn is not None:
			painter.save()
			self.overfn(painter)
			painter.restore()

	def crosstags(self, p):
		"""[(rect, text)] in scene coordinates: on a data chart, the price and
		the time at the crosshair p, on its price and time axes; none with p
		on an axis, to leave what is there (its grips) in sight"""
		fn = getattr(self, "axesfn", None)
		ax = fn() if fn is not None else None
		if ax is None or getattr(self, "pricefn", None) is None:
			return []
		px, ty, timeat = ax
		if p.x() >= px or p.y() >= ty:
			return []
		f = QFont()
		f.setPixelSize(13)
		fm = QFontMetricsF(f)
		h = fm.height() + 4
		out = []
		price = self.pricefn(p.y())
		if price is not None:
			text = f"{price:.2f}"
			out.append((QRectF(px + 1, p.y() - h / 2, fm.horizontalAdvance(text) + 10, h), text))
		text = timeat(p.x())
		if text:
			w = fm.horizontalAdvance(text) + 10
			out.append((QRectF(p.x() - w / 2, ty + 1, w, h), text))
		return out

	def moretags(self, p):
		"""the app's tags for the crosshair at p (see crossfn)"""
		fn = getattr(self, "crossfn", None)
		return (fn(p) or []) if fn is not None else []

	def drawmoretags(self, painter, p):
		tags = self.moretags(p)
		if not tags:
			return
		painter.save()
		for r, text, font, fg, bg in tags:
			if bg is not None:
				painter.fillRect(r, bg)
			painter.setFont(font)
			painter.setPen(fg)
			painter.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
		painter.restore()

	def drawcrosstags(self, painter, p):
		tags = self.crosstags(p)
		if not tags:
			return
		painter.save()
		f = QFont()
		f.setPixelSize(13)
		painter.setFont(f)
		for r, text in tags:
			painter.fillRect(r, QColor(look.TAG))
			painter.setPen(QColor("white"))
			painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
		painter.restore()

	def scrollContentsBy(self, dx, dy):
		super().scrollContentsBy(dx, dy)
		self.refreshcross()

	def refreshcross(self):
		"""the image moved or zoomed under the mouse"""
		if self.cross is not None or self.crosshair:
			self.cross = self.crossat()
			self.viewport().update()

	def wantspoints(self):
		"""whether the view waits for points: a drawing tool, picking (see
		startpick), scaling or cropping"""
		return self.tool != "select" or self.picker is not None or self.scaler is not None or self.cropper is not None

	def setcursor(self):
		"""the red cross while the view wants points (see wantspoints); else
		a cross on the image while the crosshair is on, or the hand to drag
		the image"""
		if self.wantspoints():
			self.viewport().setCursor(pointcursor())
		else:
			self.viewport().setCursor(Qt.CursorShape.CrossCursor if self.crosshair else Qt.CursorShape.OpenHandCursor)

	def setsnap(self, fn):
		"""fn(p): the point of the open, high, low or close of a candle near
		scene point p, or None; None when the image has no candles"""
		had = self.snapfn is not None
		self.snapfn = fn
		if had != (fn is not None):
			self.snapchanged.emit(fn is not None)

	def setmagnet(self, on):
		self.magnet = bool(on)
		self.magnetchanged.emit(self.magnet)

	def snap(self, p):
		"""p, moved to the price of a candle nearest by the magnet, when on
		and that price is within SNAPREACH pixels of the screen of p: one
		far from it is not where the point was meant to go"""
		if not self.magnet or self.snapfn is None:
			return p
		q = self.snapfn(p)
		if q is None or QLineF(QPointF(self.mapFromScene(q)), QPointF(self.mapFromScene(p))).length() > SNAPREACH:
			return p
		return QPointF(q)

	def clamp(self, p):
		"""p, moved inside the image"""
		r = self.sceneRect()
		p.setX(min(max(p.x(), r.left()), r.right()))
		p.setY(min(max(p.y(), r.top()), r.bottom()))
		return p

	def drawto(self, at, straight):
		"""move the end of what is being drawn to viewport point at, inside
		the image. Kept straight (shift or space held), lines and arrows
		are horizontal or vertical and circles round."""
		p = self.snap(self.scenept(at))
		if isinstance(self.drawing, CircleShape):
			self.drawing.setend(p, straight)	# straight: a circle
			return
		if isinstance(self.drawing, LineShape) and straight:
			a = self.drawing.mapToScene(self.drawing.line().p1())
			if abs(p.x() - a.x()) >= abs(p.y() - a.y()):
				p.setY(a.y())
			else:
				p.setX(a.x())
		self.drawing.setend(p)

	def wheelEvent(self, ev):
		if self.datawheel(ev):
			return
		super().wheelEvent(ev)

	def mouseDoubleClickEvent(self, ev):
		"""a double click with no gesture going on (those drawing or picking
		take theirs): on a drawing, what it does; on the image, a zoom, or by
		an edge as tall as wide again"""
		at = ev.position().toPoint()
		if self.tool != "select" or self.itemAt(at) not in (None, self.pixitem):
			super().mouseDoubleClickEvent(ev)
			return
		if self.datalike and self.pixitem is not None and self.wheelzone(at) in ("p", "t"):
			self.unstretch(self.wheelzone(at), at)	# by an edge: as tall as wide again
			return
		if self.dclickzoom:
			self.zoomstep(at)
		else:
			super().mouseDoubleClickEvent(ev)

	def contextMenuEvent(self, ev):
		"""the right button on a drawing: a menu with what it is (infofn),
		where an extended one stops (see endmenu), the configurations of
		its kind (the fib levels, the looks saved), to change it, and the
		other ones of its kind selected, to the one picked"""
		if self.drawing is not None or self.presetmenu is None:
			return super().contextMenuEvent(ev)
		shapes = set(self.shapes())
		it = next((i for i in self.items(ev.pos()) if i in shapes), None)
		if it is None:
			return super().contextMenuEvent(ev)
		if not it.isSelected():
			self.scene().clearSelection()
			it.setSelected(True)
		items = [i for i in self.scene().selectedItems() if getattr(i, "kind", "") == it.kind]
		m = QMenu(self)
		info = self.infofn(it) if self.infofn is not None else []
		for line in info:
			if isinstance(line, tuple):	# (text, fn): something to do about it
				m.addAction(line[0]).triggered.connect(lambda _=False, fn=line[1]: fn())
			else:
				m.addAction(line).setEnabled(False)	# what it is, not something to pick
		if info:
			m.addSeparator()
		if self.endmenu(m, it, self.mapToScene(ev.pos())):
			m.addSeparator()
		self.presetmenu(m, it.kind, items)
		if self.menufn is not None:
			self.menufn(m, it)
		if m.isEmpty():
			m.deleteLater()
			return super().contextMenuEvent(ev)
		self.ctxmenu = m	# for the tests
		m.exec(ev.globalPos())
		self.ctxmenu = None
		m.deleteLater()

	def zoomstep(self, at):
		"""zoom in at viewport point at, zoom in again, then fit"""
		if self.dstep < 2:
			self.dstep += 1
			self.zoom(DCLICKZOOM, at)
		else:
			if self.zoomhook is not None and self.zoomhook(None, at):
				self.dstep = 0
				return
			self.fit()

	def viewportEvent(self, ev):
		if ev.type() == QEvent.Type.Leave:
			self.setcross(None)
		# trackpad gestures (macOS): a two finger double tap zooms like a
		# double click, and pinching zooms in and out
		if ev.type() == QEvent.Type.NativeGesture and self.pixitem is not None:
			g = ev.gestureType()
			at = ev.position().toPoint()
			if g == Qt.NativeGestureType.SmartZoomNativeGesture:
				self.zoomstep(at)
				return True
			if g == Qt.NativeGestureType.ZoomNativeGesture:
				self.dstep = 0
				self.zoom(1 + ev.value(), at)
				return True
		return super().viewportEvent(ev)

	# ---- copying and pasting drawings ----
	CYCLESLACK = 3	# pixels a click may move and still pick the next drawing under it

	def nextunder(self, at):
		"""(at, the drawing under the one selected at viewport point at,
		the next down, round to the top) when drawings overlap there and
		that one alone is selected: a click there again picks it; else None"""
		shapes = set(self.shapes())
		under = [it for it in self.items(at) if it in shapes]
		sel = self.scene().selectedItems()
		if len(under) < 2 or len(sel) != 1 or sel[0] not in under:
			return None
		return QPoint(at), under[(under.index(sel[0]) + 1) % len(under)]

	def textat(self, at):
		"""(at, the text box) when one alone is selected, not being
		written, and viewport point at is on it: the button held there
		writes in it (see holdtext); else None"""
		sel = self.scene().selectedItems()
		if len(sel) != 1 or not isinstance(sel[0], TextShape) or sel[0].editing():
			return None
		return (QPoint(at), sel[0]) if sel[0] in self.items(at) else None

	def writing(self):
		"""the text box being written, or None"""
		f = self.scene().focusItem()
		return f if isinstance(f, TextShape) and f.editing() else None

	def cyclenext(self, cycle, at):
		"""a click that ends at viewport point at picks the drawing under the
		one selected, cycle (see nextunder), if it was a click there"""
		if cycle is None or (at - cycle[0]).manhattanLength() > self.CYCLESLACK:
			return
		self.scene().clearSelection()
		cycle[1].setSelected(True)

	def shapeat(self, at):
		"""the drawing at viewport point at, or near one of its points, or None"""
		h = self.handleat(at, grab=True)
		if h is not None:
			return h[0]
		it = self.itemAt(at)
		return it if it is not None and it in self.shapes() else None

	def copydrawings(self):
		"""put the drawings selected on the clipboard; whether there were any"""
		sel = [it for it in self.shapes() if it.isSelected()]
		if not sel:
			return False
		md = QMimeData()
		md.setData(DRAWMIME, json.dumps({"version": DRAWVERSION, "shapes": [it.todict() for it in sel]}).encode())
		QApplication.clipboard().setMimeData(md)
		return True

	def clipdrawings(self):
		"""the drawings on the clipboard, as saved, or []"""
		md = QApplication.clipboard().mimeData()
		if md is None or not md.hasFormat(DRAWMIME):
			return []
		try:
			shapes = json.loads(bytes(md.data(DRAWMIME)).decode()).get("shapes", [])
		except (ValueError, AttributeError):
			return []
		return [d for d in shapes if isinstance(d, dict)]

	def clipimage(self):
		"""the image on the clipboard (a screenshot copied, say), or None;
		not files copied, whose icon comes with them"""
		md = QApplication.clipboard().mimeData()
		if md is None or not md.hasImage() or md.hasUrls() or md.hasFormat(DRAWMIME):
			return None
		img = QApplication.clipboard().image()
		return None if img.isNull() else img

	def pasteimage(self, img):
		"""a drawing of image img, PASTEPART of the view at most, as large
		as it is shown at the zoom (see pastedrawings)"""
		vr = self.mapToScene(self.viewport().rect()).boundingRect()
		k = self.transform().m11() or 1
		w, h = img.width() / k, img.height() / k
		fit = min(1.0, PASTEPART * vr.width() / max(w, 1), PASTEPART * vr.height() / max(h, 1))
		return ImageShape(QRectF(0, 0, w * fit, h * fit), img)

	def pastedrawings(self, at=None):
		"""add the drawings on the clipboard (or an image there, see
		clipimage), centered at scene point at (the mouse, when it is on
		the image), selected; whether there were any"""
		if self.pixitem is None:
			return False
		items = [it for it in map(fromdict, self.clipdrawings()) if it is not None]
		img = self.clipimage() if not items else None
		if img is not None:
			items = [self.pasteimage(img)]
		if not items:
			return False
		if self.hidden:
			self.setdrawingsshown(True)
		box = QRectF()
		for it in items:
			box = box.united(it.mapRectToScene(it.boundingRect()))
		if at is None:
			v = self.viewport().mapFromGlobal(QCursor.pos())
			at = self.mapToScene(v) if self.viewport().rect().contains(v) else None
		if at is None or not self.sceneRect().contains(at):
			at = (self.mapToScene(self.viewport().rect().center()) if img is not None	# an image: in the middle
				else box.center() + QPointF(20, 20))	# next to where it was
		off = at - box.center()
		self.scene().clearSelection()
		self.undo.beginMacro("Paste")
		for it in items:
			it.setPos(it.pos() + off)
			self.additem(it)
			it.setSelected(True)
			self.pushadd(it)
		self.undo.endMacro()
		return True

	def clipkey(self, ev):
		"""copy or paste, for key event ev, or None"""
		mac = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier == Qt.KeyboardModifier.MetaModifier	# control on macOS
		if ev.matches(QKeySequence.StandardKey.Copy) or (mac and ev.key() == Qt.Key.Key_C):
			return "copy"
		if ev.matches(QKeySequence.StandardKey.Paste) or (mac and ev.key() == Qt.Key.Key_V):
			return "paste"
		return None

	def tabkey(self):
		"""Tab: the tool of the last drawing again, or select when drawing"""
		if self.drawing is not None or self.scaler is not None or self.cropper is not None:
			return
		if self.tool == "select" and self.lasttool:
			self.settool(self.lasttool)
		elif self.tool != "select":
			t = self.tool
			self.settool("select")
			self.lasttool = t

	def event(self, ev):
		# Tab takes a tool, not the focus to the next widget
		if (ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Tab
				and ev.modifiers() == Qt.KeyboardModifier.NoModifier):
			f = self.scene().focusItem()
			if not (isinstance(f, TextShape) and f.editing()):
				self.tabkey()
				return True
		# copy and paste of drawings come here before the window's shortcuts
		if ev.type() == QEvent.Type.ShortcutOverride:
			f = self.scene().focusItem()
			c = self.clipkey(ev)
			if not (isinstance(f, TextShape) and f.editing()) and (
					(c == "copy" and any(it.isSelected() for it in self.shapes()))
					or (c == "paste" and self.pixitem is not None and (self.clipdrawings() or self.clipimage() is not None))):
				ev.accept()
				return True
		return super().event(ev)

	# ---- keys ----
	INPUTFRAME = 2	# px, the border of the view getting the input (see inputframe)
	INPUTALPHA = 110	# of the accent color it is drawn in: seen, not loud

	def getsinput(self):
		"""whether the mouse and the keys go to this view: the one a
		gesture is going on in, else the one with the focus in the active
		window"""
		r = gesture.router()
		if r.active():
			return r.active(self)
		return self.hasFocus() and self.window().isActiveWindow()

	def paintEvent(self, ev):
		super().paintEvent(ev)
		if not self.inputframe or not self.getsinput():
			return
		c = QColor(look.ACCENT)
		c.setAlpha(self.INPUTALPHA)
		pen = QPen(c, self.INPUTFRAME)
		pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
		p = QPainter(self.viewport())
		p.setPen(pen)
		h = self.INPUTFRAME / 2
		p.drawRect(QRectF(self.viewport().rect()).adjusted(h, h, -h, -h))
		p.end()

	def focusInEvent(self, ev):
		super().focusInEvent(ev)
		self.viewport().update()	# its border (see inputframe)
		if self.focusfn is not None:
			self.focusfn()

	def focusOutEvent(self, ev):
		super().focusOutEvent(ev)
		self.viewport().update()

	def changeEvent(self, ev):
		super().changeEvent(ev)
		if ev.type() == QEvent.Type.ActivationChange:
			self.viewport().update()

	def keyPressEvent(self, ev):
		f = self.scene().focusItem()
		if isinstance(f, TextShape) and f.editing():
			if ev.key() == Qt.Key.Key_Escape:
				f.endedit()
			else:
				super().keyPressEvent(ev)	# typing in a text box
			return
		c = self.clipkey(ev)
		if (c == "copy" and self.copydrawings()) or (c == "paste" and self.pastedrawings()):
			return
		if self.typekey(ev):
			return
		k = ev.key()
		nav = self.navkeys
		# macOS marks the arrow keys as keypad keys
		plain = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier == Qt.KeyboardModifier.NoModifier
		if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
			if self.delkey is None or not self.delkey():
				self.deleteselected()
		elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.enterkey is not None and self.enterkey():
			pass
		elif k == Qt.Key.Key_Escape:
			self.scene().clearSelection()
			self.settool("select")
		elif k == Qt.Key.Key_Tab and ev.modifiers() == Qt.KeyboardModifier.NoModifier:
			self.tabkey()
		elif k == Qt.Key.Key_Space and plain and self.spacekey is not None:
			if not ev.isAutoRepeat() and viewat(QCursor.pos()) in (None, self):	# not with the mouse on another chart
				self.spacekey(QCursor.pos())
		elif k == Qt.Key.Key_H and ev.modifiers() == Qt.KeyboardModifier.NoModifier:
			self.togglehidden()
		elif k == Qt.Key.Key_M and ev.modifiers() == Qt.KeyboardModifier.NoModifier and self.snapfn is not None:
			self.setmagnet(not self.magnet)
		elif k in TOOLKEYS and ev.modifiers() == Qt.KeyboardModifier.NoModifier:
			self.settool(TOOLKEYS[k])
		elif k in nav and plain:
			self.navigate.emit(nav[k])
		else:
			super().keyPressEvent(ev)

	def takestyped(self, ev):
		"""whether key ev goes to what is being typed (see typedkey)"""
		t = ev.text()
		if self.typedkey is None or len(t) != 1 or ev.modifiers() & ~TYPEMODS:
			return False
		return t.isdigit() or (self.typed != "" and t.isalpha())

	def typekey(self, ev):
		"""key ev typed for typedkey: a number, letters after it, Return,
		Esc or Backspace while typing; whether it took it"""
		k = ev.key()
		if self.takestyped(ev):
			self.typed += ev.text()
		elif not self.typed:
			return False
		elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
			t, self.typed = self.typed, ""
			self.hint.emit("")
			self.typedkey(t)
			return True
		elif k == Qt.Key.Key_Backspace:
			self.typed = self.typed[:-1]
		elif k == Qt.Key.Key_Escape:
			self.typed = ""
		else:
			self.typed = ""	# something else: what was typed goes
			self.hint.emit("")
			return False
		self.hint.emit(f"Typed: {self.typed}  (Return to take it, Esc to drop it)" if self.typed else "")
		return True

ALIGNS = (("Center", "center"), ("Left", "left"), ("Right", "right"))
SNAPREACH = 16	# pixels of the screen the magnet takes a point at most
CROPREACH = 6	# pixels of the screen an edge of the crop rectangle takes the mouse at
CROPMIN = 4	# image pixels a crop rectangle has at least, or it was a click
CROPCURSORS = {"l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
	"t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
	"lt": Qt.CursorShape.SizeFDiagCursor, "rb": Qt.CursorShape.SizeFDiagCursor,
	"lb": Qt.CursorShape.SizeBDiagCursor, "rt": Qt.CursorShape.SizeBDiagCursor,
	"move": Qt.CursorShape.SizeAllCursor}

TYPING = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)	# where space is typed, and stays

def viewat(at):
	"""the image view under global point at, in the window on top there,
	whether it is the active one or not, the one on top (a graph in a
	graph, not the chart it is on), or None"""
	app = QApplication.instance()
	w = app.widgetAt(at)
	win = w.window() if w is not None else app.activeWindow()
	views = [v for v in (win.findChildren(ImageView) if win is not None else [])
		if v.isVisible() and v.viewport().rect().contains(v.viewport().mapFromGlobal(at))]
	def depth(w):
		n = 0
		while w is not None:
			n, w = n + 1, w.parentWidget()
		return n
	return max(views, key=depth, default=None)

def typingfree():
	"""whether the keys may go to the chart at the mouse: nothing is being
	typed (a box with the focus, a text box written), no menu or dialog up"""
	app = QApplication.instance()
	focus = app.focusWidget()
	if isinstance(focus, TYPING) or (isinstance(focus, QComboBox) and focus.isEditable()):
		return False
	if isinstance(focus, ImageView) and focus.scene().focusItem() is not None:
		return False	# a text box being written
	return app.activePopupWidget() is None and app.activeModalWidget() is None

def keyatmouse(obj, ev):
	"""the keys with no gesture going on (see gesture.Router.idlekey): a
	key goes to the image view under the mouse, whatever window it is in
	and whichever has the focus, as acme's point to type: its window is
	made the active one and it takes the focus, as if it had been clicked
	first. The space bar shows its tools (spacekey); the tool picked is
	that view's. Not the menus' shortcuts (Command, Control, Option), nor
	while something is being typed, or a menu or a dialog is up. Whether
	it took the key. (While a point is placed, space is the gesture's: it
	keeps the point straight.)"""
	if ev.type() != QEvent.Type.KeyPress:
		return False
	mods = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
	if mods & ~Qt.KeyboardModifier.ShiftModifier:
		return False
	app = QApplication.instance()
	focus = app.focusWidget()
	if obj is not focus:
		return False	# once, for the widget it goes to
	if not typingfree():
		return False
	v = viewat(QCursor.pos())
	if v is None:
		return False
	space = ev.key() == Qt.Key.Key_Space and mods == Qt.KeyboardModifier.NoModifier
	if space and v.spacekey is None:
		return False
	if not space and v is focus:
		return False	# it has it: as always
	if ev.isAutoRepeat() and space:
		return True
	if not v.window().isActiveWindow():
		v.window().raise_()
		v.window().activateWindow()
	v.setFocus(Qt.FocusReason.MouseFocusReason)
	if space:
		v.spacekey(QCursor.pos())
	else:
		QApplication.sendEvent(v, QKeyEvent(ev.type(), ev.key(), ev.modifiers(), ev.text(), ev.isAutoRepeat(), ev.count()))
	return True

def mapdrawing(data, side, split, base, a, b):
	"""data, the drawings as saved, with the shapes on the panel side
	("left" or "right" of x split, or "all") moved: their points above
	base go from y to a*y + b, as Scale Panel moves the image"""
	def onside(x):
		return side == "all" or (x < split if side == "left" else x >= split)
	def my(y):
		return a * y + b if y < base else y
	def mp(p):
		return [p[0], round(my(p[1]), 1)]
	out = []
	for d in data.get("shapes", []):
		d = dict(d)
		k = d.get("kind")
		if k in ("rect", "circle") and "rect" in d:
			x, y, w, h = d["rect"]
			if onside(x + w / 2):
				y0, y1 = my(y), my(y + h)
				d["rect"] = [x, round(y0, 1), w, round(y1 - y0, 1)]
		elif d.get("points"):	# pencils, trades
			if onside(d["points"][0][0]):
				d["points"] = [mp(p) for p in d["points"]]
		elif "p1" in d and "p2" in d:	# lines, arrows, fibs
			if onside(d["p1"][0]):
				d["p1"], d["p2"] = mp(d["p1"]), mp(d["p2"])
				if d.get("stops"):
					d["stops"] = [mp(p) for p in d["stops"]]
		elif "pos" in d:	# texts
			if onside(d["pos"][0]):
				d["pos"] = mp(d["pos"])
		out.append(d)
	return dict(data, shapes=out)

def movedrawing(data, dx, dy):
	"""data, the drawings as saved, with every shape moved by dx, dy, as
	Crop Panel moves them when it cuts the image"""
	def mp(p):
		return [round(p[0] + dx, 1), round(p[1] + dy, 1)]
	out = []
	for d in data.get("shapes", []):
		d = dict(d)
		if "rect" in d:
			x, y, w, h = d["rect"]
			d["rect"] = [*mp((x, y)), w, h]
		for k in ("p1", "p2", "pos"):
			if k in d:
				d[k] = mp(d[k])
		for k in ("points", "stops"):
			if d.get(k):
				d[k] = [mp(p) for p in d[k]]
		out.append(d)
	return dict(data, shapes=out)

KEPTKEYS = ("owner", "study", "nid", "note", "upto")	# what a window says of a shape, kept on its item (see ownedshape)
KEPTASIS = ("note", "upto")	# those of them that are not names

def ownedshape(d):
	"""the item of shape d (see fromdict), keeping its owner, when it has
	one: the name of the image it belongs to, when the window shows it on
	another one (a data chart's drawings on those of lower time frames);
	copies have none. Its study (the label of the drawings it goes with,
	on DayJournal's data charts) is kept too, its id (nid), what it is
	a note for (note, see DayJournal's labels.py) and the time frame it
	shows up to (upto, see DayJournal's dataview.shownupto)"""
	it = fromdict(d)
	if it is not None:
		for k in KEPTKEYS:
			if d.get(k):
				setattr(it, k, d[k] if k in KEPTASIS else str(d[k]))
	return it

def owneddict(it):
	"""shape item it as saved, with what it has of KEPTKEYS (see ownedshape)"""
	d = it.todict()
	for k in KEPTKEYS:
		if getattr(it, k, None):
			d[k] = getattr(it, k)
	return d

def renderfile(path, drawing=None):
	"""the image at path with drawing (as saved) on it, at the image's
	size, without showing it; None if it can't be read"""
	pix = QPixmap(path) if path else QPixmap()
	if pix.isNull():
		return None
	return renderdrawing(pix, drawing)

def renderdrawing(pix, drawing=None):
	"""QPixmap pix with drawing (as saved) on it, as a QImage of its size"""
	shapes = [it for it in map(fromdict, (drawing or {}).get("shapes", [])) if it is not None]
	if not shapes:
		return pix.toImage()
	sc = QGraphicsScene()
	pi = QGraphicsPixmapItem(pix)
	pi.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
	sc.addItem(pi)
	sc.setSceneRect(QRectF(pix.rect()))
	for it in shapes:
		sc.addItem(it)
	img = QImage(pix.width(), pix.height(), QImage.Format.Format_ARGB32)
	img.fill(Qt.GlobalColor.white)
	p = QPainter(img)
	p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
	sc.render(p, QRectF(img.rect()), sc.sceneRect())
	p.end()
	sc.clear()
	return img

def openfile(p):
	"""open p with the program the system has for it"""
	if sys.platform == "darwin":
		subprocess.Popen(["open", p])
	elif sys.platform.startswith("win"):
		os.startfile(p)
	else:
		subprocess.Popen(["xdg-open", p])


def namerow(dlg, form, menu, taken):
	"""the Save as field of the form for a shape: a name to keep its look
	in the menu of its tool"""
	dlg.fixed = {"Plain"}	# can't be replaced
	dlg.existing = set(taken) - dlg.fixed	# in the menu: replaced if the user says so
	dlg.namebox = NameBox(dlg.existing)
	dlg.namebox.setPlaceholderText(f"to keep this look in the {menu} menu")
	dlg.namebox.setToolTip(f"a short name, like OB; how it looks (color, width, style, label...) is "
		f"saved under it and shows up in the {menu} menu. Pick one in the list to replace it")
	form.addRow("Save as:", dlg.namebox)

def addrow(dlg, label, w):
	"""a row of the app's (see ImageView.formfn) in dlg, the properties
	form of a drawing: label and widget w, just before the name to keep
	its look under"""
	lay = dlg.layout()
	if isinstance(lay, QFormLayout):
		r, _ = lay.getWidgetPosition(dlg.namebox)
		lay.insertRow(r, label, w)
		return
	row = QHBoxLayout()	# the fib form: rows one under another
	row.addWidget(QLabel(label))
	row.addWidget(w)
	row.addStretch()
	lay.insertLayout(lay.indexOf(dlg.namerow), row)

def namekey(name):
	"""the order of the names of looks saved: by their letters and digits,
	case and punctuation ignored"""
	return ("".join(c for c in name if c.isalnum()).casefold(), name.casefold(), name)

def sortednames(d):
	"""d, {name: look}, in the order of namekey"""
	return {n: d[n] for n in sorted(d, key=namekey)}

class NameBox(QComboBox):
	"""the name to save a look under: typed, or picked from the list of
	those in the menu, to replace one"""
	def __init__(self, names=()):
		super().__init__()
		self.setEditable(True)
		self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
		self.setnames(names)

	def setnames(self, names):
		"""the names in its list, keeping the text typed"""
		t = self.text()
		self.blockSignals(True)
		self.clear()
		self.addItems(sorted(set(names), key=namekey))
		self.setEditText(t)
		self.blockSignals(False)

	def names(self):
		return [self.itemText(i) for i in range(self.count())]

	def text(self):
		return self.currentText()

	def setText(self, t):
		self.setEditText(t)

	def setPlaceholderText(self, t):
		self.lineEdit().setPlaceholderText(t)

def askreplace(parent, name, fixed, existing):
	"""whether a look may be kept under name: never one of fixed (Plain,
	Custom), and, when one by that name is already in the menu (existing),
	only if the user says to replace it"""
	if name in fixed:
		QMessageBox.warning(parent, parent.windowTitle(), f"{name} can't be replaced; use another name.")
		return False
	if name in existing:
		b = QMessageBox.question(parent, parent.windowTitle(), f"{name} is already in the menu. Replace it with this one?",
			QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
		return b == QMessageBox.StandardButton.Yes
	return True

def nametaken(dlg):
	"""whether the name given can't be used: Plain, or one in the menu the
	user did not want to replace"""
	return bool(dlg.name()) and not askreplace(dlg, dlg.name(), dlg.fixed, dlg.existing)

class RectDialog(QDialog):
	"""asks for the border width and style, fill, middle line and label of a
	rectangle; changed is emitted on every change, to show it"""
	changed = Signal()

	def __init__(self, it, parent=None):
		super().__init__(parent)
		self.setWindowTitle("Rectangle")
		form = QFormLayout(self)
		self.width = combo([(f"{w:g} px", w) for w in WIDTHS], it.width)
		form.addRow("Width:", self.width)
		self.dash = combo(DASHNAMES, it.dash)
		form.addRow("Style:", self.dash)
		self.fillbox, self.fillbtn = fillrows(self, form, "Fill", it.fill or it.color, bool(it.fill), it.alpha,
			"off: only its border, on what is under it")
		self.middlebox = QCheckBox("Line across the middle")
		self.middlebox.setChecked(it.middle)
		self.midcolor = ColorButton(it.midcolor or it.color, "Middle line color", self)
		row = QHBoxLayout()
		row.addWidget(self.middlebox)
		row.addWidget(self.midcolor)
		form.addRow(row)
		self.label = QLineEdit(it.label)
		self.label.setPlaceholderText("FVG, OB...")
		form.addRow("Label:", self.label)
		self.align = QComboBox()
		for text, a in ALIGNS:
			self.align.addItem(text, a)
		self.align.setCurrentIndex(max(0, self.align.findData(it.align)))
		form.addRow("Aligned:", self.align)
		textrows(self, form, it)
		self.labelcolor = ColorButton(it.labelcolor or it.color, "Label color", self)
		form.addRow("Label color:", self.labelcolor)
		namerow(self, form, "Rect", set(RECTSETS) | {"Plain"})
		self.color = it.color
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		form.addRow(bb)
		self.middlebox.toggled.connect(self.enable)
		self.enable()
		for sig in (self.middlebox.toggled, self.midcolor.picked,
				self.label.textChanged, self.align.currentIndexChanged, self.labelcolor.picked,
				self.width.currentIndexChanged, self.dash.currentIndexChanged):
			sig.connect(lambda *_: self.changed.emit())

	def name(self):
		return " ".join(self.namebox.text().split())

	def accept(self):
		if nametaken(self):
			return
		super().accept()

	def enable(self):
		self.midcolor.setEnabled(self.middlebox.isChecked())

	def props(self):
		return {"width": self.width.currentData(), "dash": self.dash.currentData(),
			"fill": self.fillbtn.color if self.fillbox.isChecked() else None, "alpha": alphaof(self),
			"middle": self.middlebox.isChecked(), "label": self.label.text().strip(),
			"align": self.align.currentData(), "size": self.size.currentData(), "style": self.textstyle.currentData(),
			"midcolor": None if self.midcolor.color == self.color else self.midcolor.color,
			"labelcolor": None if self.labelcolor.color == self.color else self.labelcolor.color}

def pickcolor(color, parent, title, show):
	"""ask for a color, starting at color: its name, or None. show(name) is
	called as the color changes in the dialog, to show it; the caller puts
	back what was there when it gives None"""
	dlg = QColorDialog(QColor(color), parent)
	dlg.setWindowTitle(title)
	dlg.currentColorChanged.connect(lambda c: c.isValid() and show(c.name()))
	parent.colordlg = dlg	# for the tests
	ok = dlg.exec() == QDialog.DialogCode.Accepted
	c = dlg.selectedColor()
	parent.colordlg = None
	dlg.deleteLater()
	return c.name() if ok and c.isValid() else None

class ColorButton(QPushButton):
	"""a button showing a color, that asks for another one"""
	picked = Signal()

	def __init__(self, color, title, parent=None):
		super().__init__("Color…", parent)
		self.title = title
		self.setcolor(color)
		self.clicked.connect(self.choose)

	def setcolor(self, c):
		self.color = c
		pm = QPixmap(14, 14)
		pm.fill(QColor(c))
		self.setIcon(QIcon(pm))

	def choose(self):
		old = self.color
		def show(c):
			self.setcolor(c)
			self.picked.emit()
		c = pickcolor(old, self, self.title, show)
		if c is None:
			show(old)

def fillrows(dlg, form, text, color, on, alpha, tip):
	"""rows of form for the fill of a drawing: a check (text, with tip)
	and its color, then its transparency (dlg.alpha, from alpha, 0 to 255),
	for the fill alone, not the border; (the check, its color button).
	They emit dlg.changed"""
	box = QCheckBox(text)
	box.setChecked(on)
	box.setToolTip(tip)
	btn = ColorButton(color, f"{text} color", dlg)
	row = QHBoxLayout()
	row.addWidget(box)
	row.addWidget(btn)
	row.addStretch()
	form.addRow("", row)
	dlg.alpha = QSlider(Qt.Orientation.Horizontal)
	dlg.alpha.setRange(0, 100)	# % of transparency
	dlg.alpha.setValue(round(100 - alpha * 100 / 255))
	dlg.alpha.setToolTip("transparency of the fill: 0% hides what is under it, 100% shows it all")
	dlg.alphastart = (dlg.alpha.value(), alpha)	# not moved: kept as it was, not rounded
	shown = QLabel(f"{dlg.alpha.value()}%")
	dlg.alpha.valueChanged.connect(lambda v: shown.setText(f"{v}%"))
	row = QHBoxLayout()
	row.addWidget(dlg.alpha, 1)
	row.addWidget(shown)
	form.addRow("Transparency:", row)
	def enable(on):
		btn.setEnabled(on)
		dlg.alpha.setEnabled(on)
	box.toggled.connect(enable)
	enable(on)
	for sig in (box.toggled, btn.picked, dlg.alpha.valueChanged):
		sig.connect(lambda *_: dlg.changed.emit())
	return box, btn

def alphaof(dlg):
	"""the alpha (0 to 255) of the transparency slider of fillrows in dlg"""
	v, alpha = dlg.alphastart
	if dlg.alpha.value() == v:
		return alpha
	return round((100 - dlg.alpha.value()) * 255 / 100)

VALIGNS = (("Above", "above"), ("Center", "center"), ("Below", "below"))
class TextDialog(QDialog):
	"""asks for the color, size and style of a text box, whether it has a
	frame, and its background color or none; changed is emitted on every
	change, to show it"""
	changed = Signal()

	def __init__(self, it, parent=None):
		super().__init__(parent)
		self.setWindowTitle("Text")
		form = QFormLayout(self)
		self.color = ColorButton(it.color, "Text color", self)
		form.addRow("Color:", self.color)
		textrows(self, form, it)
		self.border = QCheckBox("Frame")
		self.border.setChecked(it.border)
		form.addRow("", self.border)
		self.hasbg, self.bg = fillrows(self, form, "Background", it.bg or TEXTBG, bool(it.bg), it.alpha,
			"off: the text alone, on what is under it")
		namerow(self, form, "Text", {"Plain"})
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		form.addRow(bb)
		for sig in (self.color.picked, self.border.toggled):
			sig.connect(lambda *_: self.changed.emit())

	def name(self):
		return " ".join(self.namebox.text().split())

	def accept(self):
		if nametaken(self):
			return
		super().accept()

	def props(self):
		return {"color": self.color.color, "size": self.size.currentData(), "style": self.textstyle.currentData(),
			"border": self.border.isChecked(), "bg": self.bg.color if self.hasbg.isChecked() else "",
			"alpha": alphaof(self)}

# which way before and after go, for a line not vertical (False) or vertical (True)
EXTENDHINTS = {False: {"before": " (left)", "after": " (right)"}, True: {"before": " (up)", "after": " (down)"}}
DASHNAMES = (("Solid", "solid"), ("Dashed", "dash"), ("Dotted", "dot"))
WIDTHS = (1.0, 2.0, 3.0, 5.0, 8.0)
SIZES = (10, 12, 14, 16, 18, 22, 28, 36)

def combo(items, value):
	"""a combo box with items, (text, data), showing value"""
	c = QComboBox()
	for text, d in items:
		c.addItem(text, d)
	i = c.findData(value)
	if i < 0:
		c.addItem(str(value), value)
		i = c.count() - 1
	c.setCurrentIndex(i)
	return c

def textrows(dlg, form, it):
	"""rows of form for the size and style (TEXTSTYLES) of the text of it
	(a text box, or a drawing's label): dlg.size and dlg.textstyle"""
	dlg.size = combo([(f"{z}", float(z)) for z in SIZES], float(it.size))
	form.addRow("Text size:", dlg.size)
	dlg.textstyle = combo(TEXTSTYLES, it.style)
	dlg.textstyle.setToolTip("normal, bold, slant or both")
	form.addRow("Text style:", dlg.textstyle)
	for c in (dlg.size, dlg.textstyle):
		c.currentIndexChanged.connect(lambda *_: dlg.changed.emit())

class ShapeDialog(QDialog):
	"""asks for the color, width, line style and label of a line, arrow or
	circle, and the fill of a circle; changed is emitted on every change,
	to show it"""
	changed = Signal()

	def __init__(self, it, parent=None):
		super().__init__(parent)
		self.setWindowTitle({"line": "Line", "arrow": "Arrow", "circle": "Ellipse"}.get(it.kind, "Drawing"))
		form = QFormLayout(self)
		self.color = ColorButton(it.color, "Color", self)
		form.addRow("Color:", self.color)
		self.width = combo([(f"{w:g} px", w) for w in WIDTHS], it.width)
		form.addRow("Width:", self.width)
		self.dash = combo(DASHNAMES, it.dash)
		form.addRow("Style:", self.dash)
		self.fillbox = None
		if it.kind == "circle":
			self.fillbox, self.fillbtn = fillrows(self, form, "Fill", it.fill or it.color, bool(it.fill), it.alpha,
				"off: only its outline, on what is under it")
		self.label = QLineEdit(it.label)
		self.label.setPlaceholderText("a label for it")
		form.addRow("Label:", self.label)
		self.valign = combo(VALIGNS, it.valign)
		self.valign.setToolTip("above, across or below it")
		form.addRow("Vertical:", self.valign)
		self.align = combo(ALIGNS, it.align)
		self.align.setToolTip("at its left, in its middle, or at its right"
			+ (", past its end" if it.kind != "circle" else ""))
		form.addRow("Horizontal:", self.align)
		textrows(self, form, it)
		self.labelcolor = ColorButton(it.labelcolor or it.color, "Label color", self)
		form.addRow("Label color:", self.labelcolor)
		self.labelsame = it.labelcolor is None	# the label follows the color until one is picked
		self.labelcolor.picked.connect(self.labelpicked)
		self.color.picked.connect(self.colorpicked)
		self.extend = None
		if it.kind == "line":
			vertical = it.vertical()
			self.extend = combo([(n + EXTENDHINTS[vertical].get(e, ""), e) for n, e in EXTENDS], it.extend)
			self.extend.setToolTip("to the edges of the chart before its points, after them or both: "
				"a horizontal line to the left and right edges, a vertical one "
				"to the top and bottom, any other to where it meets the edges")
			form.addRow("Extend:", self.extend)
			self.extend.currentIndexChanged.connect(lambda *_: self.changed.emit())
			self.mark = QCheckBox("Mark its price or time on the axis")
			self.mark.setChecked(it.mark)
			self.mark.setToolTip("on a data chart, a horizontal line extended shows its price on the price axis, "
				"a vertical one its time on the time axis")
			form.addRow("", self.mark)
			self.mark.toggled.connect(lambda *_: self.changed.emit())
			# extended: a vertical line's label goes by the top or the bottom (Above, Below),
			# a horizontal one's by the left or right edge (Left, Right)
			def relabel(*_):
				on = bool(self.extend.currentData())
				vnames = ("Top", "Center", "Bottom") if on and vertical else [n for n, _ in VALIGNS]
				for i, n in enumerate(vnames):
					self.valign.setItemText(i, n)
				self.valign.setToolTip("by the top or bottom of the chart, or across the line" if on and vertical else
					"above, across or below it")
				self.align.setToolTip("by the left or right edge of the chart, or in its middle" if on and not vertical else
					"left of it, across it or right of it" if on else "at its left, in its middle, or at its right, past its end")
			self.extend.currentIndexChanged.connect(relabel)
			relabel()
		namerow(self, form, {"line": "Line", "arrow": "Arrow", "circle": "Ellipse"}.get(it.kind, "Line"), {"Plain"})
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		form.addRow(bb)
		for sig in (self.color.picked, self.width.currentIndexChanged, self.dash.currentIndexChanged,
				self.label.textChanged, self.valign.currentIndexChanged, self.align.currentIndexChanged,
				self.labelcolor.picked):
			sig.connect(lambda *_: self.changed.emit())

	def name(self):
		return " ".join(self.namebox.text().split())

	def accept(self):
		if nametaken(self):
			return
		super().accept()

	def colorpicked(self):
		if self.labelsame:
			self.labelcolor.setcolor(self.color.color)

	def labelpicked(self):
		self.labelsame = False

	def props(self):
		return {"color": self.color.color, "width": self.width.currentData(), "dash": self.dash.currentData(),
			"label": self.label.text().strip(), "valign": self.valign.currentData(),
			"align": self.align.currentData(), "size": self.size.currentData(), "style": self.textstyle.currentData(),
			"labelcolor": None if self.labelsame else self.labelcolor.color} | (
			{"extend": self.extend.currentData(), "mark": self.mark.isChecked()} if self.extend is not None else {}) | (
			{"fill": self.fillbtn.color if self.fillbox.isChecked() else None, "alpha": alphaof(self)}
			if self.fillbox is not None else {})
