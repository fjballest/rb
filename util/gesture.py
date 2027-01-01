#
# The mouse language of the image views (viewer.ImageView), in one flow
# of control, as acme reads its mouse: idle, a press on a view (or a mode
# asked for, as picking points) starts a gesture; from then on every
# mouse event and key of that window goes to it, and to nothing else,
# until it is done. Nothing else sees the clicks of a drawing being
# placed, a drag, or the keys held while doing them.
#
# A gesture is a generator. A starter, gen(view, ev), is called with the
# press ev that may start it: it returns False at once (with no yield)
# when the press is not for it, so the next starter of the view is tried.
# Otherwise it yields, once for each event, until it returns:
#
#	ev = yield		the event was taken; ev is the next one
#	ev = yield PASS		it was not: it goes on as with no gesture
#	ev = yield Wait(ms)	taken; ev is the next one or TIMEOUT, if
#				none comes within ms (a double click, a hold)
#
# A gesture ends by returning; returning AGAIN gives its last event back,
# as if it had come with no gesture going on (a press that is not for it).
# Router.begin(view, gen) runs a gesture made elsewhere (a mode: picking,
# scaling, cropping), its first yield before any event. Router.cancel
# closes the gesture: its finally clauses clean up.
#
# Events for other charts of the window (a pane of a multi-TF view, the
# chart under a graph in a graph) go to the gesture as if on its view.
# Wheel events go to a gesture only if it asked for them (begin); popups
# and dialogs opened from a gesture work as always.
#
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

PASS = "pass"	# yielded: the event is not the gesture's
AGAIN = "again"	# returned: the gesture is over, its last event goes on
TIMEOUT = None	# sent: no event came within a Wait

class Wait:
	"""yielded by a gesture: the next event, or TIMEOUT after ms"""
	def __init__(self, ms):
		self.ms = max(0, int(ms))

E = QEvent.Type
PRESSES = (E.MouseButtonPress, E.MouseButtonDblClick)
MOUSE = (E.MouseButtonPress, E.MouseButtonDblClick, E.MouseMove, E.MouseButtonRelease)
KEYS = (E.KeyPress, E.KeyRelease, E.ShortcutOverride)

def at(ev):
	"""the viewport point of mouse event ev"""
	return ev.position().toPoint()

def ispress(ev, button=Qt.MouseButton.LeftButton):
	"""ev is a press of button, the second of a double click too"""
	return ev is not None and ev.type() in PRESSES and ev.button() == button

def isfirst(ev, button=Qt.MouseButton.LeftButton):
	"""ev is a press of button, not the second of a double click (that
	goes, with no gesture going on, as a double click)"""
	return ev is not None and ev.type() == E.MouseButtonPress and ev.button() == button

def isrelease(ev, button=Qt.MouseButton.LeftButton):
	return ev is not None and ev.type() == E.MouseButtonRelease and ev.button() == button

def ismove(ev):
	return ev is not None and ev.type() == E.MouseMove

def iskey(ev, *keys):
	"""ev is a press of one of keys (any key if none given)"""
	return ev is not None and ev.type() == E.KeyPress and (not keys or ev.key() in keys)

def isdouble(ev):
	return ev is not None and ev.type() == E.MouseButtonDblClick

def iscancel(ev):
	"""Esc or the right button: what drops a gesture"""
	return iskey(ev, Qt.Key.Key_Escape) or ispress(ev, Qt.MouseButton.RightButton)

def letgo(ev, button=Qt.MouseButton.LeftButton):
	"""the button held for a drag is up: released, or a move or press
	without it (the release went elsewhere, to another app, say)"""
	if isrelease(ev, button):
		return True
	return ev is not None and ev.type() in MOUSE and not ev.buttons() & button

class Track:
	"""the mouse and keys as a gesture sees them: where the mouse was last
	(a viewport point), the modifiers held, and space held (it keeps a
	point straight, as shift does)"""
	def __init__(self, ev):
		self.at = at(ev)
		self.mods = ev.modifiers()
		self.space = False

	def see(self, ev):
		"""take what ev says of the mouse and keys; whether the point being
		placed may have to follow (it moved, or a key changed)"""
		if ev is None:
			return False
		t = ev.type()
		if t in MOUSE:
			self.at, self.mods = at(ev), ev.modifiers()
			return True
		if t in (E.KeyPress, E.KeyRelease):
			self.mods = ev.modifiers()
			if ev.key() == Qt.Key.Key_Space and not ev.isAutoRepeat():
				self.space = t == E.KeyPress
			return True
		return False

	def straight(self):
		return self.space or bool(self.mods & Qt.KeyboardModifier.ShiftModifier)

class Router(QObject):
	"""the gestures of the app's image views: at most one going on"""
	def __init__(self, app):
		super().__init__(app)
		self.view = None	# the view of the gesture going on
		self.gen = None
		self.wheel = False	# it takes the wheel
		self.mode = False	# it was begun (a mode picked from a menu), not started by a press
		self.popup = None	# the popup up when it began: on macOS a menu gone may stay one
		self.running = False	# the gesture is being run (a menu it opened shows)
		self.eatmenu = False	# a right press was taken: no context menu for it
		self.idlekey = None	# idlekey(obj, ev): the keys with no gesture (space at the mouse)
		self.timer = QTimer(self, singleShot=True)
		self.timer.timeout.connect(lambda: self.send(TIMEOUT))

	def active(self, view=None):
		"""whether a gesture is going on (on view, if given)"""
		if self.gen is not None and not isValid(self.view):
			self.drop()
		return self.gen is not None and (view is None or self.view is view)

	def begin(self, view, gen, wheel=False):
		"""run gesture gen on view now, the one going on cancelled; with
		wheel it is sent the wheel events too"""
		self.cancel()
		self.view, self.gen, self.wheel, self.mode = view, gen, wheel, True
		self.popup = QApplication.instance().activePopupWidget()
		shown(view)
		self.step(lambda: next(gen))

	def cancel(self, view=None):
		"""end the gesture going on (on view, if given), unfinished; not
		while it is being run: it sees what was ended and returns"""
		if not self.active(view) or self.running:
			return
		gen = self.gen
		self.drop()
		gen.close()

	def endmode(self, view):
		"""end the mode going on on view (see begin), unfinished: its
		image goes, with the items it was working on; a gesture started by
		a press goes on (a drag panning the chart draws it again and again)"""
		if self.mode:
			self.cancel(view)

	def drop(self):
		v = self.view
		self.timer.stop()
		self.view = self.gen = None
		self.wheel = self.mode = False
		self.popup = None
		shown(v)
		if v is not None and isValid(v) and v.gestureend is not None:
			QTimer.singleShot(0, lambda: isValid(v) and not self.active(v) and v.gestureend())

	def step(self, fn):
		"""run the gesture to its next yield (fn sends or nexts it): whether
		it took the event"""
		gen = self.gen
		self.timer.stop()
		self.running = True
		try:
			r = fn()
		except StopIteration as e:
			if self.gen is gen:
				self.drop()
			return e.value is not AGAIN
		except BaseException:
			if self.gen is gen:
				self.drop()
			raise
		finally:
			self.running = False
		if isinstance(r, Wait):
			self.timer.start(r.ms)
		return r is not PASS

	def send(self, ev):
		if self.gen is None or self.running:
			return False
		gen = self.gen
		return self.step(lambda: gen.send(ev))

	def start(self, view, ev):
		"""a press on view with no gesture going on: the view takes the
		focus, and its starters are tried in order (view.pressfn sees it
		first); whether one took it"""
		if view.focusPolicy() & Qt.FocusPolicy.ClickFocus and not view.hasFocus():
			view.setFocus(Qt.FocusReason.MouseFocusReason)	# as Qt does for a press: a gesture taking it keeps it from Qt
		if view.pressfn is not None:
			view.pressfn(ev)
		for fn in view.starters():
			gen = fn(ev)
			if gen is None or gen is False:
				continue
			self.view, self.gen, self.wheel, self.mode = view, gen, False, False
			self.popup = QApplication.instance().activePopupWidget()
			shown(view)
			self.running = True
			try:
				r = next(gen)
			except StopIteration as e:
				self.drop()
				if e.value is False:
					continue	# not for it: the next one
				return e.value is not AGAIN
			except BaseException:
				self.drop()
				raise
			finally:
				self.running = False
			if isinstance(r, Wait):
				self.timer.start(r.ms)
			return r is not PASS
		return False

	def eventFilter(self, obj, ev):
		t = ev.type()
		if t == E.ContextMenu and self.eatmenu:
			self.eatmenu = False
			return True
		if t not in MOUSE and t not in KEYS and t != E.Wheel:
			return False
		if not obj.isWidgetType() or self.running:
			return False
		if t in PRESSES:
			self.eatmenu = False
		if not self.active():
			if t in PRESSES:
				v = viewof(obj)
				return v is not None and self.took(ev, self.start(v, ev))
			if t in KEYS and self.idlekey is not None:
				return self.idlekey(obj, ev)
			return False
		app = QApplication.instance()
		if app.activePopupWidget() not in (None, self.popup):
			return False	# a menu the gesture opened, say
		win = self.view.window()
		if obj.window() is not win:
			return False	# a dialog, another window
		if t == E.Wheel and not self.wheel:
			return False
		if t in KEYS and obj is not app.focusWidget() and app.focusWidget() is not None:
			return False	# a key going on to the parents: seen already
		if t == E.ShortcutOverride:
			if ev.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
				return False	# the menus' shortcuts work
			ev.accept()	# keys come as keys, not shortcuts
			return True
		if t in MOUSE:
			if not oncharts(obj, win):
				return False	# the bars, the lists: as always
			taken = self.send(onview(self.view, ev))
		else:
			taken = self.send(ev)
		if not taken and t in PRESSES and not self.active():	# given back (AGAIN): as with no gesture
			v = viewof(obj)
			return v is not None and self.took(ev, self.start(v, ev))
		return self.took(ev, taken)

	def took(self, ev, taken):
		"""the event was taken: a right press has no context menu then"""
		if taken and ev.type() in PRESSES and ev.button() == Qt.MouseButton.RightButton:
			self.eatmenu = True
		return taken

def shown(view):
	"""view drawn again: whether it gets the input changed (its border,
	see ImageView.inputframe)"""
	if view is not None and isValid(view):
		view.viewport().update()

def viewof(w):
	"""the image view whose viewport is widget w, or None"""
	v = w.parentWidget()
	if v is not None and getattr(v, "starters", None) is not None and w is v.viewport():
		return v
	return None

def oncharts(w, win):
	"""widget w is in the viewport of an image view of window win"""
	while w is not None and w is not win:
		if viewof(w) is not None:
			return True
		w = w.parentWidget()
	return False

def onview(view, ev):
	"""mouse event ev as seen by the viewport of view"""
	vp = view.viewport()
	gp = ev.globalPosition()
	local = QPointF(vp.mapFromGlobal(gp.toPoint())) + (gp - QPointF(gp.toPoint()))
	if local == ev.position():
		return ev
	return QMouseEvent(ev.type(), local, gp, ev.button(), ev.buttons(), ev.modifiers())

def router():
	"""the app's Router, installed the first time it is asked for"""
	app = QApplication.instance()
	r = getattr(app, "gestures", None)
	if r is None:
		r = app.gestures = Router(app)
		app.installEventFilter(r)
	return r
