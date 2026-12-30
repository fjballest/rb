#
# interactive tutorials: Help ▸ Tutorials. The lessons are in
# doc/TUTORIAL.md, a ## section each, and their steps are its ###
# sections. A small window that stays on top says what to do in each
# step, a ring points at the button or the part of the window meant, and
# the step is done when the user does it (or presses Next). The lines of
# a step that start with @ say how:
#
#	@do Data View		an action, by its text (or icon text): its button
#				is pointed at, its menu and keys shown, and the
#				step is done when it is triggered; or a button,
#				named as @point names it, done when clicked
#	@point searchbox	point at a widget: an attribute of the window
#				(dotted: drawbar.undoact), Class.attr for one of
#				another window shown, or an action's button
#	@wait window Class	done when a window of that class is shown
#	@wait gone Class	done when none is shown any more
#	@wait check name	done when the app's check of that name says so
#	@wait change name	done when the value of the app's check of that
#				name is no longer what it was when the step began
#
# A lesson with @practice is meant for the app's practice data (a
# journal or roadbook made up for it), which its first card offers.
#
import re

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
	QAbstractButton, QApplication, QHBoxLayout, QLabel, QMenu, QMenuBar, QPushButton, QToolBar,
	QToolButton, QVBoxLayout, QWidget
)

from shiboken6 import isValid

from util.helpwin import docpath

FILE = "TUTORIAL.md"
POLL = 200		# ms between looks at the checks and the place of the ring
DONEWAIT = 900	# ms the ✓ is shown before the next step
RING = QColor("#ff9800")
RINGW = 3
WIDTH = 400		# of the tutor's window
WAITS = ("window", "gone", "check", "change")

class Step:
	"""a step of a lesson: what it says, and how it is done"""
	def __init__(self, title):
		self.title = title
		self.text = ""
		self.do = None		# the text of an action
		self.point = None	# what to point at
		self.wait = None	# (kind, arg), kind one of WAITS

class Lesson:
	def __init__(self, title):
		self.title = title
		self.intro = ""
		self.practice = False
		self.steps = []

def parse(text):
	"""[Lesson] of the text of TUTORIAL.md; ValueError for a bad @ line"""
	lessons, cur, body = [], None, []

	def flush():
		if cur is None:
			return
		t = "\n".join(body).strip()
		if isinstance(cur, Lesson):
			cur.intro = t
		else:
			cur.text = t

	for n, line in enumerate(text.splitlines(), 1):
		m = re.match(r"(#{2,3})\s+(.*)", line)
		if m:
			flush()
			body = []
			if m.group(1) == "##":
				cur = Lesson(m.group(2).strip())
				lessons.append(cur)
			elif lessons:
				cur = Step(m.group(2).strip())
				lessons[-1].steps.append(cur)
			continue
		if line.startswith("@") and cur is not None:
			directive(cur, line, n)
		else:
			body.append(line)
	flush()
	return lessons

def directive(cur, line, n):
	"""set what the @ line says in cur, a Lesson or a Step"""
	word, _, arg = line[1:].strip().partition(" ")
	arg = arg.strip()
	if word == "practice" and isinstance(cur, Lesson):
		cur.practice = True
	elif word == "do" and arg and isinstance(cur, Step):
		cur.do = arg
	elif word == "point" and arg and isinstance(cur, Step):
		cur.point = arg
	elif word == "wait" and isinstance(cur, Step) and arg.split(" ")[0] in WAITS and len(arg.split()) == 2:
		cur.wait = tuple(arg.split())
	else:
		raise ValueError(f"{FILE}:{n}: bad line: {line}")

def lessons():
	"""[Lesson] of the app's TUTORIAL.md, [] without one"""
	p = docpath(FILE)
	if not p:
		return []
	with open(p, encoding="utf-8") as f:
		return parse(f.read())

# ---- finding what a step names

def plain(text):
	"""text as actions are matched: no &, no …, no (keys) at the end, case
	ignored"""
	t = text.replace("&", "").replace("…", "").replace("...", "")
	return re.sub(r"\s*\([^)]*\)$", "", t).strip().casefold()

def windows(win):
	"""win and the other windows shown, win first"""
	out = [win] if win is not None else []
	return out + [w for w in QApplication.topLevelWidgets() if w is not win and w.isVisible()]

def actions(win, text):
	"""the actions named text, those of win first"""
	t = plain(text)
	out = []
	for w in windows(win):
		for a in w.findChildren(QAction):
			if a not in out and t in (plain(a.text()), plain(a.iconText())):
				out.append(a)
	return out

def isshown(w):
	"""whether widget w is on the screen (some widgets of the apps have a
	width of their own, so QWidget's is asked)"""
	return isinstance(w, QWidget) and w.isVisible() and QWidget.width(w) > 0 and w.window().isVisible()

def buttonof(a):
	"""the button shown for action a, or None"""
	for w in a.associatedObjects():
		if isinstance(w, QToolBar):
			b = w.widgetForAction(a)
			if isshown(b):
				return b
	for w in QApplication.allWidgets():
		if isinstance(w, QToolButton) and w.defaultAction() is a and isshown(w):
			return w
	return None

def classof(w, name):
	"""whether w's class (or one it comes from) is called name"""
	return any(c.__name__ == name for c in type(w).__mro__)

def shownof(name):
	"""the windows of class name shown"""
	return [w for w in QApplication.topLevelWidgets() if w.isVisible() and classof(w, name)]

def attrof(obj, path):
	"""obj's attribute at dotted path, or None"""
	for p in path.split("."):
		obj = getattr(obj, p, None)
		if obj is None:
			return None
	return obj

def isother(name):
	"""whether name is Class.attr, of another window"""
	head, dot, _ = name.partition(".")
	return bool(dot) and head[:1].isupper()

def widgetof(win, name):
	"""the widget name says: an attribute of win, Class.attr of a window
	of that class shown, or the button of an action; or None"""
	head, _, rest = name.partition(".")
	if isother(name):
		for w in shownof(head):
			x = attrof(w, rest)
			if isinstance(x, QAction):
				x = buttonof(x)
			if isinstance(x, QWidget):
				return x
		return None
	x = attrof(win, name)
	if isinstance(x, QAction):
		return buttonof(x)
	if isinstance(x, QWidget):
		return x
	for a in actions(win, name):
		b = buttonof(a)
		if b is not None:
			return b
	return None

def menupath(win, a):
	"""the menus (as menu ▸ submenu ▸ entry) where action a is, or None"""
	def walk(menu, path):
		for x in menu.actions():
			if x is a:
				return path + [x.text().replace("&", "")]
			if x.menu() is not None:
				p = walk(x.menu(), path + [x.text().replace("&", "")])
				if p:
					return p
		return None
	for w in windows(win):
		bar = w.findChild(QMenuBar)
		if bar is None:
			continue
		for x in bar.actions():
			if x.menu() is not None:
				p = walk(x.menu(), [x.text().replace("&", "")])
				if p:
					return " ▸ ".join(p)
	return None

def pushbutton(win, name):
	"""the button name says (see widgetof), when it is no action's"""
	if actions(win, name) and not isother(name):
		return None
	x = widgetof(win, name)
	return x if isinstance(x, QAbstractButton) else None

def hint(win, text):
	"""where to find the action named text: its button, menu and keys"""
	acts = actions(win, text)
	if not acts:
		b = pushbutton(win, text)
		t = b.text().replace("&", "") if b is not None else ""
		return f"Button: <b>{t}</b>" if t else ""
	out = []
	b = next((buttonof(a) for a in acts if buttonof(a) is not None), None)
	if b is not None:
		t = b.text().replace("&", "") or b.toolTip().split(":")[0]
		out.append(f"Button: <b>{t}</b>" if t else "Button: the one in the ring")
	m = next((menupath(win, a) for a in acts if menupath(win, a)), None)
	if m:
		out.append(f"Menu: {m}")
	k = next((a.shortcut() for a in acts if not a.shortcut().isEmpty()), None)
	if k is not None:
		out.append("Keys: " + k.toString(QKeySequence.SequenceFormat.NativeText))
	return " · ".join(out)

def problems(win, lesson, checks):
	"""what in lesson can't be found in win as it is now (for the tests):
	actions, the windows' attributes, checks"""
	out = []
	for s in lesson.steps:
		if s.do and not actions(win, s.do) and not isother(s.do) and not isinstance(attrof(win, s.do), QAbstractButton):
			out.append(f"{lesson.title} / {s.title}: no action {s.do}")
		if s.point and not isother(s.point) and attrof(win, s.point) is None and not actions(win, s.point):
			out.append(f"{lesson.title} / {s.title}: nothing to point at named {s.point}")
		if s.wait and s.wait[0] in ("check", "change") and s.wait[1] not in (checks or {}):
			out.append(f"{lesson.title} / {s.title}: no check {s.wait[1]}")
	return out

# ---- on the screen

class Ring(QWidget):
	"""an orange ring around a widget, over everything; the mouse goes
	through it"""
	def __init__(self):
		super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
			| Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
			| Qt.WindowType.WindowDoesNotAcceptFocus)
		self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
		self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
		self.target = None
		self.phase = 0

	def follow(self, w):
		"""put the ring around w (None hides it)"""
		self.target = w
		if not isshown(w):
			self.hide()
			return
		pad = RINGW + 3
		r = QRect(w.mapToGlobal(QPoint(0, 0)), w.size()).adjusted(-pad, -pad, pad, pad)
		if r != self.geometry() or not self.isVisible():
			self.setGeometry(r)
			self.show()
			self.raise_()
		self.phase = (self.phase + 1) % 10
		self.update()

	def paintEvent(self, ev):
		p = QPainter(self)
		p.setRenderHint(QPainter.RenderHint.Antialiasing)
		c = QColor(RING)
		c.setAlpha(150 + 10 * abs(5 - self.phase) * 2)	# it pulses
		p.setPen(QPen(c, RINGW))
		p.drawRoundedRect(self.rect().adjusted(RINGW, RINGW, -RINGW, -RINGW), 6, 6)

class Tutor(QWidget):
	"""the window of a lesson: its steps one after the other"""
	def __init__(self, win, lesson, all, checks=None, practice=None):
		super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
		self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
		self.win, self.lesson, self.all = win, lesson, all
		self.checks = checks or {}
		self.practice = practice
		self.i = -1		# the step shown; -1 the lesson's intro
		self.done = False
		self.base = None	# the value of the check of a change waited for, at the start
		self.slots = []	# (action, slot) waited for
		self.ring = Ring()
		self.setFixedWidth(WIDTH)
		self.head = QLabel()
		self.head.setStyleSheet("color: gray")
		self.title = QLabel()
		f = self.title.font()
		f.setBold(True)
		f.setPointSizeF(f.pointSizeF() * 1.25)
		self.title.setFont(f)
		self.title.setWordWrap(True)
		self.body = QLabel()
		self.body.setWordWrap(True)
		self.body.setTextFormat(Qt.TextFormat.MarkdownText)
		self.where = QLabel()
		self.where.setWordWrap(True)
		self.where.setTextFormat(Qt.TextFormat.RichText)
		self.status = QLabel()
		self.practicebtn = QPushButton()
		self.practicebtn.clicked.connect(self.topractice)
		self.backbtn = QPushButton("◀ Back")
		self.backbtn.clicked.connect(lambda: self.go(self.i - 1))
		self.nextbtn = QPushButton("Next ▶")
		self.nextbtn.setDefault(True)
		self.nextbtn.clicked.connect(self.next)
		self.lessonsbtn = QToolButton()
		self.lessonsbtn.setText("Lessons")
		self.lessonsbtn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
		m = QMenu(self.lessonsbtn)
		for l in all:
			m.addAction(l.title, lambda l=l: self.golesson(l))
		self.lessonsbtn.setMenu(m)
		buttons = QHBoxLayout()
		buttons.addWidget(self.lessonsbtn)
		buttons.addStretch()
		buttons.addWidget(self.backbtn)
		buttons.addWidget(self.nextbtn)
		v = QVBoxLayout(self)
		v.addWidget(self.head)
		v.addWidget(self.title)
		v.addWidget(self.body)
		v.addWidget(self.where)
		v.addWidget(self.practicebtn)
		v.addWidget(self.status)
		v.addLayout(buttons)
		self.timer = QTimer(self, interval=POLL)
		self.timer.timeout.connect(self.poll)
		self.nexttimer = QTimer(self, singleShot=True, interval=DONEWAIT)
		self.nexttimer.timeout.connect(self.next)
		self.go(-1)
		self.timer.start()

	def step(self):
		return self.lesson.steps[self.i] if 0 <= self.i < len(self.lesson.steps) else None

	def go(self, i):
		"""show step i (-1 the intro, len(steps) the end)"""
		self.unwait()
		self.nexttimer.stop()
		n = len(self.lesson.steps)
		self.i = max(-1, min(i, n))
		self.done = False
		s = self.step()
		self.setWindowTitle(f"Tutorial: {self.lesson.title}")
		self.backbtn.setEnabled(self.i > -1)
		self.practicebtn.hide()
		self.where.hide()
		self.status.setText("")
		if self.i == -1:
			self.head.setText(f"Lesson {self.all.index(self.lesson) + 1} of {len(self.all)}")
			self.title.setText(self.lesson.title)
			self.body.setText(self.lesson.intro)
			self.nextbtn.setText("Start ▶")
			p = self.practice
			if self.lesson.practice and p is not None and not p.isin(self.win):
				self.practicebtn.setText(p.LABEL)
				self.practicebtn.show()
		elif s is None:
			self.head.setText(f"{self.lesson.title}")
			self.title.setText("Lesson done")
			k = self.all.index(self.lesson)
			more = k + 1 < len(self.all)
			self.body.setText(f"That was **{self.lesson.title}**."
				+ (f" Next: **{self.all[k + 1].title}**." if more else " That was the last lesson."))
			self.nextbtn.setText("Next Lesson ▶" if more else "Close")
		else:
			self.head.setText(f"{self.lesson.title} · step {self.i + 1} of {n}")
			self.title.setText(s.title)
			self.body.setText(s.text)
			if s.do:
				h = hint(self.win, s.do)
				self.where.setText(h)
				self.where.setVisible(bool(h))
			waits = s.do or s.wait
			self.nextbtn.setText("Skip ▶" if waits else "Next ▶")
			self.status.setText("Your turn…" if waits else "")
			if s.do:
				self.waitfor(s.do)
			if s.wait and s.wait[0] == "change":
				self.base = self.value(s.wait[1])
		self.adjustSize()
		self.poll()
		self.place()

	def next(self):
		n = len(self.lesson.steps)
		if self.i < n:
			self.go(self.i + 1)
			return
		k = self.all.index(self.lesson)
		if k + 1 < len(self.all):
			self.golesson(self.all[k + 1])
		else:
			self.close()

	def golesson(self, lesson):
		self.lesson = lesson
		self.go(-1)

	def topractice(self):
		w = self.practice.show(self.win)
		if w is not None:
			self.win = w
			self.go(0)

	def waitfor(self, text):
		"""the step is done when the action named text is triggered, or the
		button clicked (one of a window that may not be shown yet: see poll)"""
		for a in actions(self.win, text):
			slot = lambda _=False: self.isdone()
			a.triggered.connect(slot)
			self.slots.append((a.triggered, slot))
		b = None if self.slots else pushbutton(self.win, text)
		if b is not None:
			slot = lambda _=False: self.isdone()
			b.clicked.connect(slot)
			self.slots.append((b.clicked, slot))

	def unwait(self):
		for sig, slot in self.slots:
			try:
				sig.disconnect(slot)
			except (RuntimeError, TypeError):	# its action or button is gone
				pass
		self.slots = []

	def isdone(self):
		"""the step is done: ✓, and the next one in a moment"""
		if self.done:
			return
		self.done = True
		self.unwait()
		self.status.setText("✓ Done")
		self.nextbtn.setText("Next ▶")
		self.nexttimer.start()

	def poll(self):
		"""see whether the step's wait is over; keep the ring on its target
		and this window usable over a modal dialog"""
		if self.win is not None and not isValid(self.win):
			self.close()	# its window is gone
			return
		s = self.step()
		target = None
		if s is not None:
			name = s.point or s.do
			target = widgetof(self.win, name) if name else None
			if s.wait and not self.done and self.waited(s.wait):
				self.isdone()
			if s.do and not self.done and not self.slots:	# its window shown now
				self.waitfor(s.do)
				h = hint(self.win, s.do)
				self.where.setText(h)
				self.where.setVisible(bool(h))
		self.ring.follow(target)
		self.overmodal()

	def waited(self, wait):
		kind, arg = wait
		if kind == "window":
			return bool(shownof(arg))
		if kind == "gone":
			return not shownof(arg)
		if kind == "change":
			return self.value(arg) != self.base
		return bool(self.value(arg))

	def value(self, name):
		"""what the app's check name says of the window now"""
		fn = self.checks.get(name)
		try:
			return fn(self.win) if fn else None
		except RuntimeError:	# a widget of it is gone
			return None

	def overmodal(self):
		"""a modal dialog blocks the other windows: this one becomes its
		child, to be used with it, and goes back once it is closed"""
		m = QApplication.activeModalWidget()
		if m is self.parent() or m is self:
			return
		if m is None and self.parent() is None:
			return
		self.reparent(m)

	def reparent(self, m):
		old = self.parent()
		if old is not None and isValid(old):
			old.removeEventFilter(self)
		pos = self.pos()
		self.setParent(m, self.windowFlags())
		if m is not None:
			m.installEventFilter(self)	# back before it is hidden, and maybe deleted with this
		self.move(pos)
		self.show()

	def eventFilter(self, obj, ev):
		if obj is self.parent() and ev.type() == QEvent.Type.Hide:
			self.reparent(None)
		return False

	def place(self):
		"""at the top right of the window, or the left if the ring is there"""
		g = self.win.frameGeometry() if self.win is not None else QApplication.primaryScreen().availableGeometry()
		x, y = g.right() - self.width() - 24, g.top() + 90
		r = QRect(x, y, self.width(), self.height())
		if self.ring.isVisible() and r.intersects(self.ring.geometry()):
			x = g.left() + 24
		self.move(x, y)

	def closeEvent(self, ev):
		self.unwait()
		self.timer.stop()
		self.ring.close()
		super().closeEvent(ev)

tutors = {}	# the window -> the tutor shown for it

def start(win, lesson=None, checks=None, practice=None):
	"""show the tutor on win, at lesson (the first one by default); the
	tutor, or None without lessons"""
	all = lessons()
	if not all:
		return None
	old = tutors.pop(win, None)
	if old is not None:
		try:
			old.close()
		except RuntimeError:	# closed already
			pass
	lesson = next((l for l in all if lesson is not None and l.title == lesson.title), all[0])
	t = tutors[win] = Tutor(win, lesson, all, checks, practice)
	t.destroyed.connect(lambda: tutors.pop(win, None))
	t.show()
	return t

def addmenu(menu, win, checks=None, practice=None):
	"""a Tutorials submenu in menu (the Help menu): an entry per lesson,
	and the practice data's when given (with its label and show(win)); the
	submenu, or None without lessons"""
	all = lessons()
	if not all:
		return None
	sub = menu.addMenu("&Tutorials")
	for l in all:
		sub.addAction(l.title, lambda l=l: start(win, l, checks, practice))
	if practice is not None:
		sub.addSeparator()
		sub.addAction(practice.LABEL, lambda: practice.show(win))
	return sub
