#
# a popup with the keys of a window, to be reminded of them: ? in the
# window, or Help ▸ Keyboard Shortcuts. Those of its menus and buttons
# come from their actions; those of an image (util/viewer.py) from its
# table, VIEWKEYS, the drawing tools' keys and the app's own (its
# ImageView.keyhelp). Any key or click closes it.
#
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QMenuBar

KEY = "?"
COLUMN = 22	# rows of keys in a column of the popup, at most

def install(win, view=None, menu=None):
	"""? in win shows its keys, and those of view, an ImageView, when
	given; menu (the Help menu) gets Keyboard Shortcuts too"""
	a = QAction("Keyboard Shortcuts", win)
	a.setShortcut(QKeySequence(KEY))
	a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
	a.triggered.connect(lambda: show(win, view))
	win.addAction(a)	# not in the menu: a key with no modifier is the window's, not the system menu's
	if menu is not None:
		menu.addAction("Keyboard Shortcuts (?)", lambda: show(win, view))
	return a

def keytext(seq):
	"""how keys are shown: a QKeySequence, a standard key or several, or a name"""
	if isinstance(seq, str):
		return seq
	if isinstance(seq, tuple):
		return "  ".join(keytext(k) for k in seq)
	return QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText)

def menukeys(menu, seen):
	"""[(keys, what)] of the actions of menu and its submenus with keys"""
	out = []
	for a in menu.actions():
		if a.menu() is not None:
			out += menukeys(a.menu(), seen)
		elif a.shortcuts() and id(a) not in seen and a.text().strip():
			seen.add(id(a))
			keys = "  ".join(keytext(s) for s in a.shortcuts())
			out.append((keys, a.text().replace("&&", "\0").replace("&", "").replace("\0", "&").rstrip(".…")))
	return out

def sections(win, view=None):
	"""[(title, [(keys, what)])] of the keys of win and view"""
	out, seen = [], set()
	if view is not None:
		from util import drawbar, viewer
		keys = [(k, f"{text} tool") for _, text, k, _ in drawbar.TOOLS]
		out.append(("Drawing", keys + list(viewer.VIEWKEYS)))
		if getattr(view, "keyhelp", None):
			out.append(("Moving around", list(view.keyhelp)))
	bar = win.findChild(QMenuBar)
	if bar is not None:
		for a in bar.actions():
			if a.menu() is not None:
				keys = menukeys(a.menu(), seen)
				if keys:
					out.append((a.text().replace("&", ""), keys))
	rest = [a for a in win.findChildren(QAction) if a.shortcuts() and id(a) not in seen
		and a.text().strip() and a.shortcuts()[0] != QKeySequence(KEY)]
	more = menukeys(holder(rest), seen) if rest else []
	if more:
		out.append(("More", more))
	return out

def holder(actions):
	"""a menu with actions, to read them as one"""
	m = QMenu()
	m.addActions(actions)
	return m

def section(title, keys):
	rows = "".join(f"<tr><td align='right'><b>{escape(keytext(k))}</b></td><td>&nbsp;&nbsp;{escape(w)}</td></tr>"
		for k, w in keys)
	return f"<p><b>{title}</b></p><table cellspacing='2'>{rows}</table>"

class Popup(QFrame):
	"""the keys, in columns, over the window; closed by any key or click"""
	def __init__(self, win, secs):
		super().__init__(win, Qt.WindowType.Popup)
		self.setFrameShape(QFrame.Shape.StyledPanel)
		row = QHBoxLayout(self)
		row.setContentsMargins(16, 12, 16, 12)
		row.setSpacing(28)
		col, n = [], 0
		for title, keys in secs:
			if col and n + len(keys) > COLUMN:
				row.addWidget(self.column(col), 0, Qt.AlignmentFlag.AlignTop)
				col, n = [], 0
			col.append(section(title, keys))
			n += len(keys) + 2
		if col:
			row.addWidget(self.column(col), 0, Qt.AlignmentFlag.AlignTop)

	def column(self, parts):
		l = QLabel("".join(parts))
		l.setTextFormat(Qt.TextFormat.RichText)
		return l

	def keyPressEvent(self, ev):
		self.close()

def show(win, view=None):
	"""the popup with the keys of win (and view), in its middle"""
	p = Popup(win, sections(win, view))
	p.adjustSize()
	r = win.frameGeometry()
	p.move(r.center() - p.rect().center())
	p.show()
	win.keyhelp = p	# kept while shown
	return p
