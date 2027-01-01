#
# Menus of the menu bar whose items list things that change (recent
# journals, the windows open, configurations saved): filled when those
# may have changed, once no menu of the menu bar is open, never as one
# opens. On macOS the system draws the menu bar's menus, and one whose
# items change as it opens can be left on the screen, stuck open.
# The same file is in RoadBook (rb) and DayJournal (pyjou); keep them the same.
#
from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

class _Filler(QObject):
	"""the menus kept filled, and whether a menu of the menu bar is open"""
	def __init__(self, app):
		super().__init__(app)
		self.menus = []	# [(menu, fill)]
		self.opened = set()	# the menus of the menu bar open (shown, not yet hidden)
		self.watched = set()	# ids of the menus whose opening is followed
		self.timer = QTimer(self)
		self.timer.setSingleShot(True)
		self.timer.setInterval(0)
		self.timer.timeout.connect(self.refill)
		app.focusWindowChanged.connect(lambda _: self.timer.start())
		app.applicationStateChanged.connect(lambda _: self.timer.start())

	def watch(self, m):
		"""follow whether m is open; once it closes, the menus are filled again
		(what was picked in it may have changed what they list)"""
		if id(m) in self.watched:
			return
		self.watched.add(id(m))
		m.aboutToShow.connect(lambda: self.opened.add(id(m)))
		m.aboutToHide.connect(lambda: (self.opened.discard(id(m)), self.timer.start()))
		m.destroyed.connect(lambda: (self.opened.discard(id(m)), self.watched.discard(id(m))))

	def refill(self):
		if self.opened:
			return	# again once it is closed
		self.menus = [(m, f) for m, f in self.menus if isValid(m)]
		for m, fill in list(self.menus):
			fill()
			plain(m)

def plain(m):
	"""the actions under menu m that have no menu role set given none: on macOS Qt
	guesses one from their text, and may take a name listed for About, Settings or Quit"""
	for a in m.actions():
		if a.menuRole() == QAction.MenuRole.TextHeuristicRole:
			a.setMenuRole(QAction.MenuRole.NoRole)
		if a.menu() is not None:
			plain(a.menu())

	def drop(self, m):
		self.menus = [(x, f) for x, f in self.menus if x is not m]

_filler = None

def _get():
	global _filler
	if _filler is None:
		_filler = _Filler(QApplication.instance())
	return _filler

def keepfilled(menu, fill):
	"""menu, of the menu bar, filled by fill() soon and again whenever what
	it lists may have changed (see changed): not as it opens"""
	f = _get()
	f.menus.append((menu, fill))
	menu.destroyed.connect(lambda: f.drop(menu))
	f.watch(menu)
	f.timer.start()	# once the window that has it is made

def watchbar(bar):
	"""follow the menus of menu bar bar: while one is open the menus kept
	filled are left as they are"""
	f = _get()
	for a in bar.actions():
		if a.menu() is not None:
			f.watch(a.menu())

def clear(m):
	"""menu m emptied, with the submenus made in it (QMenu.clear keeps them)"""
	for a in m.actions():
		sm = a.menu()
		if sm is not None and sm.parent() is m:
			sm.deleteLater()
	m.clear()

def changed():
	"""what the menus kept filled list may have changed: they are filled
	again soon, once no menu of the menu bar is open"""
	_get().timer.start()
