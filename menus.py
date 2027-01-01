#
# main window menus, toolbar and the list of recently used roadbooks
#
import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QToolBar, QToolButton

from util.drawbar import applystyle
from imgwin import ImageViewer, buttonstyle

from data import RoadBook
import prefs
from icons import icon
from util.winlayout import windowmenu
from version import VERSION
from util import keyhelp, look, menufill, tutor
from util.helpwin import addtopics, showguide
from util.upath import IGNOREDEFAULT, ignorepatterns, isignored, istemp, uniqpaths

RECENTMAX = 10
QUICKMAX = 6	# roadbooks with their own toolbar button

def setting(key, default=None):
	"""one of RoadBook's own settings (the [settings] of ~/lib/roadbook)"""
	return prefs.get("settings", key, default)

def setsetting(key, value):
	prefs.put("settings", key, value)

def trashdropped():
	"""whether the captures dropped on a trade go to the Trash once copied
	into the roadbook (File ▸ Move Dropped Captures to Trash)"""
	return setting("trashdropped", "true") != "false"

RECENTIGNORE = "recentignore"	# the setting with the names Open Recent leaves out

def recentignore():
	"""the patterns of the roadbook names Open Recent leaves out (Settings ▸ Open Recent)"""
	return ignorepatterns(setting(RECENTIGNORE, IGNOREDEFAULT))

def recentrbs():
	"""recently used roadbook directories, newest first, each once"""
	return uniqpaths(p for p in prefs.load("recent").values() if p)

def shownrbs():
	"""the recent roadbooks Open Recent offers: those whose names Settings ▸
	Open Recent hides left out"""
	ignore = recentignore()
	return [p for p in recentrbs() if not isignored(p, ignore)]

def addrecent(path):
	if istemp(path):	# a test's, or the practice roadbook
		return
	l = uniqpaths([path] + recentrbs())
	saverecent(l[:RECENTMAX])

def clearrecent():
	saverecent([])

def saverecent(paths):
	prefs.save("recent", {str(i + 1): p for i, p in enumerate(paths)})
	menufill.changed()	# Open Recent

def rbname(path, paths):
	"""a short name for path, with its parent when another one has the same name"""
	name = os.path.basename(path.rstrip(os.sep)) or path
	same = [p for p in paths if os.path.basename(p.rstrip(os.sep)) == name]
	if len(same) > 1:
		parent = os.path.basename(os.path.dirname(path.rstrip(os.sep)))
		return f"{parent}/{name}"
	return name

def mkaction(dwin, text, fn, iconname=None, shortcut=None, tip=None, role=None):
	a = QAction(text, dwin)
	if iconname:
		a.setIcon(icon(iconname))
	if shortcut:
		a.setShortcut(QKeySequence(shortcut))
	if tip:
		a.setToolTip(tip)
		a.setStatusTip(tip)
	# no role unless given: on macOS Qt otherwise guesses one from the text,
	# and moved View ▸ Setups to the application menu as its Preferences
	a.setMenuRole(role if role is not None else QAction.MenuRole.NoRole)
	a.triggered.connect(lambda _=False: fn())
	return a

def noroles(menu):
	"""give no menu role to the actions under menu that have none set: on
	macOS Qt guesses one from their text, and took View ▸ Setups (and the
	guide's Settings topic) for the Preferences of the application menu"""
	for a in menu.actions():
		if a.menuRole() == QAction.MenuRole.TextHeuristicRole:
			a.setMenuRole(QAction.MenuRole.NoRole)
		if a.menu() is not None:
			noroles(a.menu())

TYPECOLORS = {"B": "#7a50c8", "D": "#2a6fdb", "R": "#23965a"}

def typestyle(letter):
	"""the look of the toggle of a trade type: its letter on its
	color when on, grey when off"""
	c = TYPECOLORS.get(letter, "#56606b")
	return (f"QToolButton {{ font-weight: bold; min-width: 18px; max-width: 18px;"
		f" padding: 1px 3px; margin: 2px 1px; border-radius: 4px;"
		f" border: 1px solid {c}; color: {c}; background: transparent; }}"
		f" QToolButton:checked {{ color: white; background: {c}; }}")

def typecolors(obj, field):
	"""the colors of a cell of the trades table: the type's letter in
	white on the color of its toggle"""
	if field != "type":
		return None
	c = TYPECOLORS.get(obj.type or "D", "#56606b")
	return QColor(c), QColor("white")

def selected(tbl):
	"""the object of the row selected in table tbl, or None"""
	rows = tbl.view.selectionModel().selectedRows()
	return tbl.model.objat(rows[0].row()) if rows else None

def graphwin(d):
	"""the graphics window of RoadBook's window d, when shown"""
	g = d.graphwindow
	return g if g is not None and g.isVisible() else None

# what the steps of the tutorials wait for (doc/TUTORIAL.md, @wait check)
TUTORCHECKS = {
	"trade": lambda d: getattr(selected(d.tradestbl), "trade", None),
	"trades": lambda d: len(d.rb.trades) if d.rb else 0,
	"unsaved": lambda d: d.rb is not None and d.rb.dirty,
	"saved": lambda d: d.rb is not None and not d.rb.dirty,
	"features": lambda d: tuple(sorted(getattr(selected(d.tradestbl), "has", None) or ())),
	"quickfilter": lambda d: d.quicktext.text(),
	"types": lambda d: tuple(sorted(d.hiddentypes)),
	"graphtrade": lambda d: getattr(graphwin(d) and graphwin(d).trade, "trade", None),
	"drawings": lambda d: len(graphwin(d).view.shapes()) if graphwin(d) else 0,
	"filtered": lambda d: d.winfilter is not None,
}

class MainMenus:
	"""builds the menu bar and toolbar of the DataWindow dwin.
	located are roadbooks found on disk, offered after the recent ones."""
	def __init__(self, dwin, located=None):
		self.dwin = dwin
		self.located = located or []
		self.quick = []
		d = dwin
		self.new = mkaction(d, "&New Roadbook…", d.newroadbook, "new", QKeySequence.StandardKey.New,
			"create a new roadbook")
		self.open = mkaction(d, "&Open Roadbook…", d.openroadbook, "open", QKeySequence.StandardKey.Open,
			"open a roadbook directory")
		self.save = mkaction(d, "&Save", d.saveroadbook, "save", QKeySequence.StandardKey.Save,
			"save the roadbook")
		self.saveas = mkaction(d, "Save &As…", d.saveroadbookas, "saveas", "Ctrl+Shift+S",
			"save the (filtered) roadbook in another directory")
		self.backup = mkaction(d, "&Backups…", d.backups, "backup", "Ctrl+B",
			"back up the roadbook, clean up old backups or restore one")
		self.trash = mkaction(d, "&Move Dropped Captures to Trash", lambda: setsetting("trashdropped",
			str(self.trash.isChecked()).lower()), tip="move the captures dropped on a trade to the Trash once they are copied "
			"into the roadbook's graphs")
		self.trash.setCheckable(True)
		self.trash.setChecked(trashdropped())
		self.quit = mkaction(d, "&Quit", d.close, "quit", QKeySequence.StandardKey.Quit,
			role=QAction.MenuRole.QuitRole)
		self.recent = QMenu("Open &Recent", d)
		self.recent.setIcon(icon("recent"))
		menufill.keepfilled(self.recent, self.fillrecent)	# not as it opens
		self.mkmenubar()
		self.mktoolbar()
		self.updaterecent()

	def mkmenubar(self):
		d = self.dwin
		mb = d.menuBar()
		f = mb.addMenu("&File")
		f.addAction(self.new)
		f.addAction(self.open)
		f.addMenu(self.recent)
		f.addSeparator()
		f.addAction(self.save)
		f.addAction(self.saveas)
		f.addAction(self.backup)
		f.addSeparator()
		f.addAction(self.trash)
		f.addAction(mkaction(d, "&Import Operations…", d.importoperations,
			tip="the trades of a list of trades exported from TradingView or Tradovate, to go through them in DayJournal and import some, with captures"))
		f.addAction(mkaction(d, "DayJournal &Folder…", d.choosedayjournal,
			tip="the DayJournal folder whose candles give the prices of trades"))
		f.aboutToShow.connect(lambda: self.trash.setChecked(trashdropped()))
		f.addSeparator()
		# NoRole: on macOS Qt would move it to the application menu, out of File
		f.addAction(mkaction(d, "&Settings…", d.settings, shortcut="Ctrl+,",
			tip="the account, the trade types and the saved filters", role=QAction.MenuRole.NoRole))
		# and the application menu's Preferences on macOS, as usual there
		f.addAction(mkaction(d, "Preferences…", d.settings,
			tip="the account, the trade types and the saved filters", role=QAction.MenuRole.PreferencesRole))
		f.addSeparator()
		f.addAction(self.quit)

		t = d.tradestbl
		e = mb.addMenu("&Edit")
		e.addAction(mkaction(d, "&New Trade…", t.add_row, shortcut="Ctrl+T", tip="add a trade"))
		e.addAction(mkaction(d, "&Edit Trade…", t.edit_row, shortcut="Ctrl+E", tip="edit the selected trade"))
		e.addAction(mkaction(d, "&Delete Trade", t.delete_row, tip="delete the selected trade"))
		e.addSeparator()
		e.addAction(mkaction(d, "Recompute Euros of Trade", d.recomputeselected,
			tip="set the euros of the selected trade from its points, size and the instrument's money per point"))
		e.addAction(mkaction(d, "Recompute Euros of Trades Listed…", d.recomputelisted,
			tip="set the euros of the trades listed (the filtered ones, when filtering) from their points, size and the instrument's money per point"))
		e.addAction(mkaction(d, "Infer Prices of Trade", d.inferselected,
			tip="set the entry, stop, target and exit prices of the selected trade from its points, "
			"its times and the candles in the DayJournal folder"))
		e.addAction(mkaction(d, "Infer Prices of Trades Listed…", d.inferlisted,
			tip="set the prices of the trades listed from the candles in the DayJournal folder"))
		e.addSeparator()
		e.addAction(mkaction(d, "&Find and Replace…", d.findintable, "find",
			QKeySequence.StandardKey.Find, "find in the table shown"))
		for tbl in d.tables():
			tbl.findshortcut.setEnabled(False)	# the menu has it

		v = mb.addMenu("&View")
		for i, dock in enumerate(d.leftdocks):
			v.addAction(mkaction(d, dock.windowTitle(), lambda dock=dock: self.showdock(dock),
				shortcut=f"Ctrl+{i+1}" if i < 9 else None))
		v.addSeparator()
		v.addAction(mkaction(d, "Expand or Collapse All Trades", d.tradestbl.model.toggleall,
			shortcut="Ctrl+Shift+E"))
		v.addSeparator()
		v.addAction(mkaction(d, "&Graphics", t.graphics, "graphics", "Ctrl+G", "show the graphs of the selected trade"))
		v.addAction(mkaction(d, "&Filter…", d.filter, "filter", "Ctrl+Shift+F", "filter the trades"))
		v.addAction(mkaction(d, "&Statistics", d.stats, "stats", tip="show the statistics"))
		v.addSeparator()
		tbm = v.addMenu("&Toolbar")
		g = QActionGroup(d)
		g.setExclusive(True)
		self.styleacts = {}
		for st, text in (("both", "Icons and Text"), ("icons", "Icons Only"), ("text", "Text Only")):
			a = tbm.addAction(text)
			a.setCheckable(True)
			a.setChecked(st == buttonstyle())
			a.triggered.connect(lambda _=False, st=st: self.setbuttonstyle(st, save=True))
			g.addAction(a)
			self.styleacts[st] = a
		panels = v.addMenu("Side &Panels")
		for dock in d.rightdocks:
			tv = dock.toggleViewAction()
			tv.setMenuRole(QAction.MenuRole.NoRole)	# "Feature Setups" is no Preferences
			panels.addAction(tv)

		mb.addMenu(windowmenu(d))
		h = mb.addMenu("&Help")
		guide = h.addAction("RoadBook &User Guide")
		guide.setShortcut(QKeySequence.StandardKey.HelpContents)
		guide.triggered.connect(lambda: showguide("RoadBook"))
		addtopics(h, "RoadBook")
		import practice
		tutor.addmenu(h, d, TUTORCHECKS, practice)
		keyhelp.install(d, None, h)
		h.addAction(mkaction(d, "&About RoadBook", self.about, role=QAction.MenuRole.AboutRole))
		noroles(mb)
		menufill.watchbar(mb)

	def mktoolbar(self):
		d = self.dwin
		tb = QToolBar("File", d)
		tb.setObjectName("filetoolbar")
		tb.setMovable(False)
		tb.setFloatable(False)
		tb.setIconSize(QSize(20, 20))
		tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
		self.new.setIconText("New")
		self.open.setIconText("Open")
		self.save.setIconText("Save")
		self.saveas.setIconText("Save As")
		self.backup.setIconText("Backup")
		tb.addAction(self.new)
		# open, with the recent roadbooks in its drop down
		ob = QToolButton(tb)
		ob.setDefaultAction(self.open)
		ob.setMenu(self.recent)
		ob.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
		ob.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
		tb.addWidget(ob)
		tb.addAction(self.save)
		tb.addAction(self.saveas)
		tb.addAction(self.backup)
		tb.addSeparator()
		self.toolbar = tb
		self.typeacts = []
		self.typesep = tb.addSeparator()	# the type toggles go before it
		self.mktypes()
		self.quickgroup = QActionGroup(d)
		self.quickgroup.setExclusive(True)
		look.toolbar(tb)
		d.addToolBar(tb)

	def mktypes(self):
		"""a toggle on the toolbar for each trade type (B, D, R...), on
		to show its trades; those hidden last time stay off"""
		from query import tradetypes
		tb = self.toolbar
		for a in self.typeacts:
			tb.removeAction(a)
		self.typeacts = []
		types = tradetypes()
		hidden = set(getattr(self.dwin, "hiddentypes", ())) & set(types)
		for letter in sorted(types):
			a = QAction(letter, self.dwin)
			a.setCheckable(True)
			a.setChecked(letter not in hidden)
			a.setMenuRole(QAction.MenuRole.NoRole)
			tip = f"show the {types[letter]} trades ({letter})"
			a.setToolTip(tip)
			a.setStatusTip(tip)
			a.toggled.connect(lambda _=False: self.typestoggled())
			tb.insertAction(self.typesep, a)
			w = tb.widgetForAction(a)
			if w is not None:
				w.setStyleSheet(typestyle(letter))
			self.typeacts.append(a)
		self.restyle(buttonstyle())
		if hidden != getattr(self.dwin, "hiddentypes", set()):
			self.dwin.showtypes(hidden)

	def typestoggled(self):
		if getattr(self, "quiettypes", False):
			return
		hidden = {a.text() for a in self.typeacts if not a.isChecked()}
		self.dwin.showtypes(hidden)

	def setbuttonstyle(self, style, save=False):
		"""show the buttons of the toolbar and of the graph windows with
		their icons and text, their icons only, or their text only"""
		if save:
			setsetting("buttonstyle", style)
		self.restyle(style)
		for st, a in getattr(self, "styleacts", {}).items():
			a.setChecked(st == style)
		for w in QApplication.topLevelWidgets():
			if isinstance(w, ImageViewer):
				w.setbuttonstyle(style)

	def restyle(self, style):
		"""the toolbar in style; the roadbooks' buttons keep their names, as
		their icons are all the same book"""
		applystyle(self.toolbar, style)
		if hasattr(self.dwin, "tables"):	# the buttons under the tables
			for t in self.dwin.tables():
				t.setbuttonstyle(style)
		for a in self.quick:
			w = self.toolbar.widgetForAction(a)
			if w is not None and style == "icons":
				w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

	def candidates(self):
		"""roadbooks to offer: recent ones first, then those found on disk"""
		ignore = recentignore()
		paths = uniqpaths([p for p in recentrbs() if RoadBook.isRoadBook(p)] + list(self.located))
		return [p for p in paths if not isignored(p, ignore)]

	def updaterecent(self):
		"""a button for each of the most recent roadbooks, the open one checked"""
		d = self.dwin
		for a in self.quick:
			self.toolbar.removeAction(a)
			self.quickgroup.removeAction(a)
		self.quick = []
		cur = os.path.realpath(d.rb.dir) if d.rb and d.rb.dir else None
		paths = self.candidates()[:QUICKMAX]
		for p in paths:
			a = QAction(icon("book"), rbname(p, paths), d)
			a.setToolTip(f"open {p}")
			a.setStatusTip(f"open {p}")
			a.setCheckable(True)
			a.setChecked(os.path.realpath(p) == cur)
			a.triggered.connect(lambda _=False, p=p: self.openrecent(p))
			self.quickgroup.addAction(a)
			self.toolbar.addAction(a)
			self.quick.append(a)
		self.restyle(buttonstyle())

	def fillrecent(self):
		m = self.recent
		menufill.clear(m)
		paths = shownrbs()
		for p in paths:
			a = m.addAction(f"{rbname(p, paths)}    {os.path.dirname(p)}")
			a.setEnabled(RoadBook.isRoadBook(p))
			a.triggered.connect(lambda _=False, p=p: self.openrecent(p))
		if not paths:
			m.addAction("No recent roadbooks").setEnabled(False)
		m.addSeparator()
		clear = m.addAction("Clear Recent")
		clear.setEnabled(bool(paths))
		clear.triggered.connect(self.clear)

	def clear(self):
		clearrecent()
		self.updaterecent()

	def openrecent(self, p):
		self.dwin.openroadbook1(p)
		self.updaterecent()	# checks the open one again if the user cancelled

	def showdock(self, dock):
		dock.show()
		dock.raise_()

	def about(self):
		QMessageBox.about(self.dwin, "About RoadBook",
			"<b>RoadBook</b><p>A trading roadbook: trades, setups, features, "
			"graphs and statistics.</p>"
			f"<p>Version {VERSION}</p>")
