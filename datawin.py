#
# Data window (main window): the tables of the roadbook, the calendar,
# statistics and the account; the trade form is in tradeform.py
#
import calendar
import os
import sys
import traceback
from datetime import date, timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
	QApplication, QDialog, QDockWidget, QFileDialog, QMainWindow, QMenu, QToolButton,
	QMessageBox, QTableView, QWidget
)

import addedtrades
from checklist import CheckBoxGroup
from data import (
	RoadBook, Trade, Setup, Feature, Instrument, Currency, TRADEVIEWORDER,
	TRADEVIEWRDONLY, tradeexample,
	setupexample, featureexample, instrumentexample, currencyexample, fetchrates, tradedir
)
from calwin import TradeCalendar, daysign, tradeorder
from filterwin import FilterWindow, TextFilterEdit
import imgwin
from imgwin import ImageViewer
from util.upath import samepath, showpath
from menus import MainMenus, addrecent, typecolors
from backup import BackupDialog
from objtbl import ObjectTable
import query
from stats import StatTotals, StatUnit, tradevalue
from statswin import StatsWindow, TodayPanel
from tradeform import TradeEdit

def setfeats(q):
	q.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable|QDockWidget.DockWidgetFeature.DockWidgetFloatable)

class DataWindow(QMainWindow):
	def __init__(self, app, rbs=None):
		super().__init__()
		self.app = app
		self.setWindowTitle("RoadBook")
		self.resize(1500,800)
		self.setAcceptDrops(True)	# lists of trades of TradingView (opswin)
		self.r = None
		self.rb = None
		self.info = ""

		self.graphwindow = None
		self.filterwindow = None
		self.winfilter = None	# the filter window's Filter, or None
		self.quickfilter = None	# the TextFilter of the trades tab's text box, or None
		self.hiddentypes = query.hiddentypes()	# trade types (letters) the toolbar's toggles hide
		self.statswindow = None

		self.tradestbl = self.mktradestbl()
		self.setupstbl = self.mksetupstbl()
		self.featurestbl = self.mkfeaturestbl()
		self.instrumentstbl = self.mkinstrumentstbl()
		self.currenciestbl = self.mkcurrenciestbl()
		self.settingsdlg = None
		self.adding = False	# a trade is being added: Today stays in front
		self.calendar = TradeCalendar()
		self.calendar.tradeSelected.connect(self.calendartrade)
		self.calendar.tradeActivated.connect(self.calendaropen)
		self.calendar.monthChanged.connect(self.calendarmonth)

		trades = QDockWidget("Trades", self)
		setfeats(trades)
		trades.setWidget(self.tradestbl)
		caldock = QDockWidget("Calendar", self)
		setfeats(caldock)
		caldock.setWidget(self.calendar)
		setups = QDockWidget("Setups", self)
		setfeats(setups)
		setups.setWidget(self.setupstbl)
		features = QDockWidget("Features", self)
		setfeats(features)
		features.setWidget(self.featurestbl)
		instruments = QDockWidget("Instruments", self)
		setfeats(instruments)
		instruments.setWidget(self.instrumentstbl)
		currencies = QDockWidget("Currencies", self)
		setfeats(currencies)
		currencies.setWidget(self.currenciestbl)

		w = QWidget(self)
		w.setFixedSize(0,0)
		self.setCentralWidget(w)

		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, trades)
		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, setups)
		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, caldock)
		self.tabifyDockWidget(trades, caldock)
		self.tabifyDockWidget(caldock, setups)
		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, features)
		self.tabifyDockWidget(setups, features)
		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, instruments)
		self.tabifyDockWidget(features, instruments)
		self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, currencies)
		self.tabifyDockWidget(instruments, currencies)

		self.featchecks = CheckBoxGroup([])
		self.featchecks.dirtied.connect(self.dirtied)
		checks = QDockWidget("Trade Features", self)
		setfeats(checks)
		checks.setWidget(self.featchecks)
		self.featcheckswidget = checks
		self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, checks)

		self.setupchecks = CheckBoxGroup([])
		self.setupchecks.dirtied.connect(self.dirtied)
		checks = QDockWidget("Feature Setups", self)
		setfeats(checks)
		checks.setWidget(self.setupchecks)
		self.setupcheckswidget = checks
		self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, checks)
		self.tabifyDockWidget(self.featcheckswidget, self.setupcheckswidget)

		self.today = TodayPanel(self.rb)
		today = QDockWidget("Today", self.rb)
		setfeats(today)
		today.setWidget(self.today)
		self.todaywidget = today
		self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, today)
		self.tabifyDockWidget(self.setupcheckswidget, self.todaywidget)

		self.todaywidget.raise_()

		trades.raise_()
		self.tradesdock = trades

		self.featuresdock = features
		self.leftdocks = [trades, caldock, setups, features, instruments, currencies]
		self.rightdocks = [self.featcheckswidget, self.setupcheckswidget, self.todaywidget]
		self.menus = MainMenus(self, rbs)

		self.updateTitle()
		# the trade's features only while the trades are seen, the setups of a
		# feature only while the features are
		trades.visibilityChanged.connect(lambda _: QTimer.singleShot(0, self.syncdocks))
		features.visibilityChanged.connect(lambda _: QTimer.singleShot(0, self.syncdocks))
		trades.topLevelChanged.connect(lambda _: QTimer.singleShot(0, self.syncdocks))
		features.topLevelChanged.connect(lambda _: QTimer.singleShot(0, self.syncdocks))
		# once the event loop runs, the window and its first roadbook are in place
		QTimer.singleShot(0, self.shrinkrightdock)
		QTimer.singleShot(0, self.syncdocks)

	@staticmethod
	def seen(dock):
		"""the dock is shown, not behind another tab"""
		return dock.isVisible() and not dock.visibleRegion().isEmpty()

	def syncdocks(self):
		"""show Trade Features with the trades and Feature Setups with the
		features, keeping Today the tab in front when it was"""
		if self.isMinimized() or not self.isVisible():
			return
		front = self.seen(self.todaywidget)
		for dock, owner in ((self.featcheckswidget, self.tradesdock),
				(self.setupcheckswidget, self.featuresdock)):
			want = self.seen(owner)
			if dock.isVisible() != want and not dock.isFloating():
				dock.setVisible(want)
			elif dock.isFloating() and dock.isVisible() != want:
				dock.setVisible(want)
		if front:
			self.todaywidget.raise_()

	def shrinkrightdock(self):
		# docks are never made narrower than their minimum, so ask for 1 pixel
		# on the right and give the rest to the trades on the left
		self.resizeDocks([self.tradesdock, self.todaywidget], [self.width(), 1],
			Qt.Orientation.Horizontal)

	def moveTo(self, delta):
		# move to next prev callback
		if delta > 0:
			self.tradestbl.next()
		if delta < 0:
			self.tradestbl.prev()

	def updatetoday(self):
		self.today = TodayPanel(self.rb)
		self.todaywidget.setWidget(self.today)

	def newroadbook(self):
		file_path, _ = QFileDialog.getSaveFileName(
			self, "New Roadbook", tradedir(), "")
		if not file_path or not self.mayleave("Create"):
			return
		try:
			RoadBook.mknew(file_path)
			rb = RoadBook()
			rb.load(file_path)
		except Exception as e:
			QMessageBox.warning(
            	self,
            	"Failed to save",
            	f"Failed to save: {e}")
			return
		self.changedata(rb)
		self.updateTitle()

	def offerlost(self):
		"""ask what to do with the trades added that the roadbook does not
		have (see addedtrades): put them back, drop them, or cancel; False on cancel"""
		lost = addedtrades.lost(self.rb)
		if not lost:
			return True
		qm = QMessageBox
		box = qm(qm.Icon.Warning, "Trades added are missing", "These trades were added, but the roadbook does not have them:\n\n"
			+ "\n".join(RoadBook.tradename(a) for a in lost), qm.StandardButton.Cancel, self)
		back = box.addButton("Put Them Back", qm.ButtonRole.AcceptRole)
		forget = box.addButton("Forget Them", qm.ButtonRole.DestructiveRole)
		box.setDefaultButton(back)
		box.exec()
		if box.clickedButton() is back:
			addedtrades.putback(self.rb, lost)
			self.refreshnames()
			self.applyfilters()
			self.dirtiedTrades()
		elif box.clickedButton() is forget:
			addedtrades.drop(self.rb, {a.trade for a in lost})
		else:
			return False
		return True

	def settleadded(self):
		"""check that the trades added are on disk, and say what is wrong"""
		try:
			wrong = addedtrades.settle(self.rb)
		except (OSError, ValueError) as e:	# the list stays, to check it later
			wrong = [f"Can't check that they are saved: {e}"]
		if wrong:
			QMessageBox.warning(self, "Trades added", "\n".join(wrong))

	def mayleave(self, verb):
		"""whether the roadbook can be left to verb (Quit, Open, Create):
		nothing added is lost, and its changes are saved or dropped"""
		if self.rb is None:
			return True
		if not self.offerlost():
			return False
		if self.rb.dirty:
			return self.keepchanges(verb)
		self.settleadded()
		return True

	def keepchanges(self, verb):
		"""ask what to do with the roadbook's unsaved changes before verb
		(Quit, Open, Create): save them, drop them or cancel; False on cancel
		or when saving fails"""
		from imgwin import asksave
		qm = QMessageBox
		r = asksave(self, "Unsaved changes", "The roadbook has unsaved changes. Save them first?", verb,
			changes=self.rb.changes)
		if r == qm.StandardButton.Cancel:
			return False
		if r == qm.StandardButton.Save:
			try:
				self.saveroadbook()
			except Exception as e:
				QMessageBox.warning(self, "Failed to save", f"Failed to save: {e}")
				return False
			return not self.rb.dirty
		addedtrades.drop(self.rb)	# left unsaved on purpose
		return True

	def askuser(self, msg):
		qm = QMessageBox
		r = qm.question(self, '', msg, qm.StandardButton.Yes, qm.StandardButton.No)
		return r == qm.StandardButton.Yes

	def openroadbook1(self, s):
		if not RoadBook.isRoadBook(s):
			QMessageBox.warning(
            	self,
            	"Not a roadBook",
            	"The selected directory does not contain a roadbook.")
			return
		if not self.mayleave("Open"):
			return
		rb = RoadBook()
		rb.load(s)
		self.changedata(rb)
		self.updateTitle()

	def openroadbook(self):
		file_path = QFileDialog.getExistingDirectory(
			self, "Open Roadbook", tradedir(), QFileDialog.Option.ShowDirsOnly)
		if file_path:
			self.openroadbook1(file_path)

	def saveroadbook(self):
		if not self.rb or not self.rb.dir:
			QMessageBox.warning(
            	self,
            	"No roadBook",
            	"Do not have a roadbook to save")
			return
		self.offerlost()
		self.rb.save()
		self.settleadded()
		self.updateTitle()

	def backups(self):
		if not self.rb or not self.rb.dir:
			QMessageBox.warning(self, "No roadBook", "Do not have a roadbook to back up")
			return
		dlg = BackupDialog(self)
		dlg.restored.connect(self.reload)
		dlg.exec()

	def reload(self):
		"""read the roadbook again from disk, dropping changes in memory"""
		rb = RoadBook()
		rb.load(self.rb.dir)
		self.changedata(rb)
		self.updateTitle()

	def saveroadbookas(self):
		if not self.rb or not self.rb.dir:
			QMessageBox.warning(
            	self,
            	"No roadBook",
            	"Do not have a roadbook to save")
			return
		file_path, _ = QFileDialog.getSaveFileName(
			self, "Save (Filtered) Roadbook as", tradedir(), "")
		if not file_path:
			return
		if samepath(file_path, self.rb.dir):	# its own folder: all of it, as Save
			self.saveroadbook()
			return
		self.rb.save(file_path, filtered=True)

	def edittrade(self, trade, filepath=None):
		if trade.trade == 0:
			trade.trade = self.rb.nextId()
			# selecting it once added must not hide Today
			self.adding = True
			QTimer.singleShot(0, lambda: setattr(self, "adding", False))
		try:
			w = TradeEdit(self.rb, trade, filepath=filepath)
			w.changed.connect(self.dirtiedTrades)
			return w.exec() == QDialog.DialogCode.Accepted
		except Exception as e:
			print(e, file=sys.stderr)
			return False
	def calendartrade(self, t):
		"""a day was clicked in the calendar: select its first trade"""
		self.tradestbl.selectobj(t)

	def calendaropen(self, t):
		"""a day was double clicked: select its first trade and show the trades"""
		self.tradestbl.selectobj(t)
		self.tradesdock.raise_()

	def calendarmonth(self, y, m):
		"""the calendar moved to another month: show that month in the trades table"""
		M = self.tradestbl.model
		ts = [t for t in M.ordered() if t.datein and (t.datein.year, t.datein.month) == (y, m)]
		if not ts:
			return
		M.collapseexcept(ts)
		row = M.rowofgroup((y, m))
		if row >= 0:
			self.tradestbl.view.scrollTo(M.index(row, 0), QTableView.ScrollHint.PositionAtTop)

	def initialgroups(self):
		"""open only the last year, month and week of trades; when that week
		just started (its last trade is on Monday or Tuesday), the week before too"""
		M = self.tradestbl.model
		ts = [t for t in M.ordered() if t.datein]
		if not ts:
			return
		keep = [ts[-1]]
		d = ts[-1].datein
		if d.weekday() <= 1:
			monday = d - timedelta(days=d.weekday())
			before = [t for t in ts if t.datein < monday]
			if before:
				keep.append(before[-1])
		M.collapseexcept(keep)
		QTimer.singleShot(0, self.tradestbl.view.scrollToBottom)

	def refreshcalendar(self):
		if self.rb is None:
			return
		trades = self.rb.filteredtrades if self.rb.filteredtrades is not None else self.rb.trades
		self.calendar.settrades(trades, self.rb.account.neutral if self.rb.account else 0)

	def tradegroups(self, t):
		"""year, month and week of a trade, for the trades table"""
		d = t.datein or date.min
		y, m = d.year, d.month
		w = d.isocalendar()[1]
		return [((y,), str(y)), ((y, m), calendar.month_name[m]), ((y, m, w), f"Week {w}")]

	def groupinfo(self, trades):
		v = sum(tradevalue(t, StatUnit.Euros) for t in trades)
		neutral = self.rb.account.neutral if self.rb and self.rb.account else 0
		n = len(trades)
		return f"{n} trade{'s' if n != 1 else ''}, {v:+.0f}€", daysign(v, neutral)

	def selectedtrade(self, t):
		if t and t.has is None:
			t.has = set([])
		if t:
			self.calendar.showdate(t.datein)
		fset = t.has if t else []
		self.featcheckswidget.setWindowTitle(f"Trade {t.trade} Features")
		self.featchecks.updateitems = fset
		self.featchecks.set_items(self.rb.featureNames(t.setup), fset)
		if self.featcheckswidget.isVisible() and not self.adding:
			self.featcheckswidget.raise_()
		if self.graphwindow is not None and self.graphwindow.isVisible():
			self.tradegraphics(t)

	def mkgraph(self, p, desc=''):
		self.graphwindow = ImageViewer(p, desc=desc)
		self.graphwindow.moved.connect(self.moveTo)
		self.graphwindow.jumped.connect(self.tradestbl.edge)

	def tradegraphics(self, t):
		if self.rb is None:
			return
		p = self.rb.graphpaths(t)
		if self.graphwindow is None:
			self.mkgraph(p, desc=t.notes)
		self.graphwindow.trade, self.graphwindow.rb = t, self.rb
		self.graphwindow.setimage(p, desc=t.notes or '')
		self.graphwindow.show()

	def selectedfeature(self, f):
		if f and f.setups is None:
			f.setups = set([])
		fset = f.setups if f else []
		x = f"{f.feature} Setups" if f else "Setups"
		self.setupchecks.updating(fset)
		self.setupcheckswidget.setWindowTitle(x)
		self.setupchecks.set_items(self.rb.setupNames(), fset)
		if self.setupcheckswidget.isVisible():
			self.setupcheckswidget.raise_()

	def mkfilter(self):
		self.filterwindow = FilterWindow(self.rb)
		self.filterwindow.filterChanged.connect(self.setfilter)
		self.filterwindow.savedChanged.connect(self.quicktext.check)

	def setfilter(self, flt):
		"""the filter window's filter, None for none"""
		self.winfilter = flt
		self.applyfilters()

	def setquickfilter(self, text):
		"""the text box of the trades tab; empty text filters nothing"""
		try:
			self.quickfilter = self.mkquery(text) if text else None
		except ValueError as e:
			print(f"rb: filter {text!r}: {e}", file=sys.stderr)
			return
		self.applyfilters()

	def mkquery(self, text):
		"""the query.Query of text, knowing the roadbook's names"""
		return query.Query(text, known=query.known(self.rb) if self.rb else None,
			saved=query.savedfilters(), types=query.tradetypes())

	def fillsavedmenu(self):
		m = self.savedmenu
		m.clear()
		saved = query.savedfilters()
		for name in sorted(saved, key=str.casefold):
			a = m.addAction(f"@{name}    {saved[name]}")
			a.triggered.connect(lambda _=False, n=name: self.quicktext.settext("@" + n))
		if not saved:
			m.addAction("No saved filters (save them in the filter window)").setEnabled(False)
		m.addSeparator()
		m.addAction("Filter Window…", self.filter)

	def shown(self, trades):
		"""the trades whose type is not hidden by the toolbar's toggles"""
		return [t for t in trades if (t.type or "D") not in self.hiddentypes]

	def applyfilters(self):
		"""list the trades that pass both the filter window's filter and
		the trades tab's text filter"""
		if self.rb is None:
			return
		if self.winfilter is None and self.quickfilter is None and not self.hiddentypes:
			self.rb.filteredtrades = None
		else:
			trades = self.shown(self.rb.trades)
			for flt in (self.winfilter, self.quickfilter):
				if flt is not None:
					trades = flt.apply(trades)
			self.rb.filteredtrades = trades
		self.updateinfo()
		self.tradestbl.changedata(self.rb.listedtrades(), self.rb.trades)
		self.refreshcalendar()
		self.updatetoday()	# Today's figures count the listed trades too
		if self.statswindow:
			self.statswindow.plotchanged()

	def filter(self):
		if self.filterwindow is None:
			self.mkfilter()
		else:
			self.filterwindow.refresh()	# tags may have been written in the notes
		self.filterwindow.show()
		self.filterwindow.raise_()

	def settings(self):
		if self.settingsdlg is None:
			from settingswin import SettingsDialog
			self.settingsdlg = SettingsDialog(self)
			self.settingsdlg.changed.connect(self.settingschanged)
		self.settingsdlg.refresh()
		self.settingsdlg.show()
		self.settingsdlg.raise_()

	def showtypes(self, hidden):
		"""show only the trades whose type is not in hidden (the toolbar's
		B, D, R... toggles)"""
		self.hiddentypes = set(hidden)
		query.savehiddentypes(self.hiddentypes)
		self.applyfilters()

	def settingschanged(self):
		self.menus.mktypes()	# the trade types may have changed
		self.refreshfilter()
		self.quicktext.check()
		self.tradestbl.refresh()

	def mkstats(self):
		self.statswindow = StatsWindow(self.rb)

	def stats(self):
		if self.statswindow is None:
			self.mkstats()
		self.statswindow.show()

	def dirtied(self):
		if not self.rb:
			return
		self.rb.dirty = True
		self.updateTitle()

	def dirtiedTrades(self):
		self.dirtied()
		self.updatetoday()
		self.updateinfo()
		self.refreshcalendar()
		if self.statswindow:
			self.statswindow.plotchanged()


	def tables(self):
		return [self.tradestbl, self.setupstbl, self.featurestbl, self.instrumentstbl, self.currenciestbl]

	def findintable(self):
		"""find in the table with the focus, else the one shown, else the trades"""
		# tabbed docks behind another one are still "visible"
		shown = [t for t in self.tables() if t.isVisible() and not t.visibleRegion().isEmpty()]
		focus = QApplication.focusWidget()
		for tbl in shown:
			if focus is not None and tbl.isAncestorOf(focus):
				tbl.find()
				return
		if shown:
			shown[0].find()
			return
		self.tradesdock.show()
		self.tradesdock.raise_()
		self.tradestbl.find()

	def updateTitle(self):
		if hasattr(self, "menus"):
			self.menus.save.setEnabled(bool(self.rb and self.rb.dir))
			self.menus.backup.setEnabled(bool(self.rb and self.rb.dir))
		if self.rb and self.rb.dirty and self.rb.dir:
			self.setWindowTitle(f"RoadBook {showpath(self.rb.dir)} (unsaved)")
		elif self.rb and self.rb.dir:
			self.setWindowTitle(f"RoadBook {showpath(self.rb.dir)}")
		elif self.rb:
			self.setWindowTitle("RoadBook")
		else:
			self.setWindowTitle("No RoadBook")


	def updateinfo(self):
		if self.rb is None or not self.rb.account:
			self.info = ""
			return
		trades = self.rb.listedtrades()
		tots = StatTotals(self.rb.account, trades)
		self.info = f"Δ{tots.total:+.0f}€ R={tots.pcent:.1f}%"

	def infofn(self):
		self.updateinfo()
		return self.info

	def mktradestbl(self):
		tbl = ObjectTable(tradeexample(), [], lambda: Trade(), TRADEVIEWORDER, TRADEVIEWRDONLY,
			drop=True, editor=self.edittrade, info=self.infofn,
			extrabuttons=("Graphics", "Filter", "Stats"),
			groupby=self.tradegroups, sortkey=tradeorder, groupinfo=self.groupinfo, name="trades")
		tbl.model.cellcolors = typecolors	# the type on its toggle's color
		tbl.added.connect(lambda _: self.todaywidget.raise_())
		tbl.removed.connect(lambda t: addedtrades.drop(self.rb, {t.trade}))
		orig = tbl.view.drop	# a list of trades of TradingView dropped is imported (opswin)
		tbl.view.drop = lambda paths: (lambda rest: orig(rest) if rest and orig else None)(self.droppedops(paths))
		tbl.selected.connect(self.selectedtrade)
		tbl.graphicsRequested.connect(self.tradegraphics)
		tbl.filterRequested.connect(self.filter)
		tbl.statsRequested.connect(self.stats)
		self.quicktext = TextFilterEdit(mkquery=self.mkquery)
		self.quicktext.setMinimumWidth(160)
		self.quicktext.edited.connect(self.setquickfilter)
		tbl.addwidget(self.quicktext, 1)
		# the saved filters, to use one in the box
		b = QToolButton()
		b.setText("@")
		b.setToolTip("the filters saved in the filter window: pick one to use it here")
		b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
		self.savedmenu = QMenu(b)
		self.savedmenu.aboutToShow.connect(self.fillsavedmenu)
		b.setMenu(self.savedmenu)
		tbl.addwidget(b)
		tbl.dirtied.connect(self.dirtied)
		tbl.dirtied.connect(self.refreshcalendar)
		tbl.edited.connect(self.dirtiedTrades)
		tbl.fieldChanged.connect(self.tradeFieldChanged)
		return tbl

	def mknamestbl(self, example, factory, renamed, canremove=None, name=None):
		"""table for setups, features, instruments or currencies"""
		tbl = ObjectTable(example, [], factory, hasedit=False, uniquekey=True, canremove=canremove,
			name=name)
		tbl.dirtied.connect(self.dirtied)
		tbl.renamed.connect(renamed)
		tbl.removed.connect(self.refreshfilter)
		tbl.fieldChanged.connect(self.nameFieldChanged)
		return tbl

	def tradeFieldChanged(self, t, name):
		"""a trade cell was edited or replaced: add the instrument, setup
		or features it now names if the roadbook does not have them"""
		if self.rb is None or name not in ("instrument", "setup", "has"):
			return
		if t.instrument:
			t.instrument = self.rb.instrumentname(t.instrument)
		self.rb.defaultinstr(t.instrument)
		self.rb.defaultsetup(t.setup)
		self.rb.defaultfeatures(t.has, t.setup)
		self.refreshnames()
		self.dirtiedTrades()

	def nameFieldChanged(self, o, name):
		"""same for the setups of a feature and the currency of an instrument"""
		if self.rb is None:
			return
		if name == "setups":
			self.rb.defaultsetups(o.setups)
		elif name == "currency":
			self.rb.defaultcurrency(o.currency)
		else:
			return
		self.refreshnames()

	def refreshnames(self):
		"""show setups, features, instruments or currencies added to the roadbook"""
		rb = self.rb
		added = False
		for tbl, objs in [(self.setupstbl, rb.setups), (self.featurestbl, rb.features),
				(self.instrumentstbl, rb.instruments), (self.currenciestbl, rb.currencies)]:
			if tbl.model.rowCount() != len(objs):
				tbl.changedata(objs)
				added = True
		if added:
			self.featchecks.set_items(rb.featureNames())
			self.refreshfilter()

	def refreshfilter(self):
		if self.filterwindow is not None:
			self.filterwindow.refresh()

	def canremove(self, what, name, used):
		if self.rb is None:
			return True
		if used(name):
			QMessageBox.warning(self, f"{what} in use", f"{what} {name} is in use")
			return False
		return True

	def mksetupstbl(self):
		return self.mknamestbl(setupexample(), lambda: Setup(), self.renamedSetup,
			lambda o: self.canremove("Setup", o.setup, self.rb.setupUsed), "setups")
	def renamedSetup(self, oname, nname):
		if self.rb is None:
			return
		try:
			if oname is not None:
				self.rb.rensetup(oname, nname)
			self.dirtied()
			self.tradestbl.refresh()
			if self.filterwindow is not None:
				self.filterwindow.refresh()
		except Exception as e:
			print(e, file=sys.stderr)
	def mkfeaturestbl(self):
		tbl = self.mknamestbl(featureexample(), lambda: Feature(), self.renamedFeature,
			lambda o: self.canremove("Feature", o.feature, self.rb.featureUsed), "features")
		tbl.selected.connect(self.selectedfeature)
		tbl.addbutton("ClearAll", "Remove all the features from the trades listed "
			"(only the filtered ones when a filter is on). Asks first.", self.clearfeatures)
		tbl.addbutton("AutoFeatures", "Look for each feature's name and its aka names as "
			"words in the notes of the trades listed, ignoring case, and add the features "
			"found to those trades. Features for other setups are not added.", self.autofeatures)
		return tbl

	def clearfeatures(self):
		if self.rb is None:
			return
		trades = self.rb.listedtrades()
		n = sum(1 for t in trades if t.has)
		if n == 0:
			QMessageBox.information(self, "ClearAll", "No trade listed has features.")
			return
		if not self.askuser(f"Remove the features of {n} trade{'s' if n != 1 else ''}?"):
			return
		self.rb.clearfeatures(trades)
		self.featureschanged()

	def autofeatures(self):
		if self.rb is None:
			return
		nfeat, ntrades = self.rb.autofeatures(self.rb.listedtrades())
		if nfeat:
			self.featureschanged()
			msg = f"Added {nfeat} feature{'s' if nfeat != 1 else ''} to {ntrades} trade{'s' if ntrades != 1 else ''}."
		else:
			msg = "No new features found in the notes."
		QMessageBox.information(self, "AutoFeatures", msg)

	def recomputeeuros(self, trades, what):
		if self.rb is None or not trades:
			return
		if len(trades) > 1 and not self.askuser(f"Recompute the euros of {what} from their points, "
				"size and the instrument's money per point and currency?"):
			return
		n = self.rb.recomputeeuros(trades)
		if n:
			self.tradestbl.refresh()
			self.dirtiedTrades()
		QMessageBox.information(self, "Recompute Euros",
			f"Changed the euros of {n} of {len(trades)} trade{'s' if len(trades) != 1 else ''}." if n
			else "The euros were already right.")

	def recomputeselected(self):
		cur = self.tradestbl.view.currentIndex()
		t = self.tradestbl.model.objat(cur.row()) if cur.isValid() else None
		if t is None:
			QMessageBox.information(self, "Recompute Euros", "Select a trade first.")
			return
		self.recomputeeuros([t], f"trade {t.trade}")

	def recomputelisted(self):
		if self.rb is None:
			return
		ts = list(self.rb.listedtrades())
		self.recomputeeuros(ts, f"the {len(ts)} trades listed")

	def inferprices(self, trades, what):
		"""the prices of trades from the candles of the DayJournal folder"""
		import djdata
		if self.rb is None or not trades:
			return
		if len(trades) > 1 and not self.askuser(f"Set the prices of {what} from the candles in {djdata.folder()}?"):
			return
		QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
		try:
			n, bad = djdata.inferprices(trades, self.rb.findInstrument)
		finally:
			QApplication.restoreOverrideCursor()
		if n:
			self.tradestbl.refresh()
			self.dirtiedTrades()
		msg = f"Set the prices of {n} of {len(trades)} trade{'s' if len(trades) != 1 else ''}." if n \
			else "No prices changed."
		whys = {}
		for t, why in bad:
			whys.setdefault(why, []).append(str(t.trade))
		for why, ns in whys.items():
			more = f" and {len(ns) - 10} more" if len(ns) > 10 else ""
			msg += f"\n\nNot for {'trade' if len(ns) == 1 else 'trades'} {', '.join(ns[:10])}{more}: {why}."
		QMessageBox.information(self, "Infer Prices", msg)

	def inferselected(self):
		cur = self.tradestbl.view.currentIndex()
		t = self.tradestbl.model.objat(cur.row()) if cur.isValid() else None
		if t is None:
			QMessageBox.information(self, "Infer Prices", "Select a trade first.")
			return
		self.inferprices([t], f"trade {t.trade}")

	def inferlisted(self):
		if self.rb is None:
			return
		ts = list(self.rb.listedtrades())
		self.inferprices(ts, f"the {len(ts)} trades listed")

	def importoperations(self):
		import opswin
		self.opswin = opswin.importoperations(self)

	def droppedops(self, paths):
		"""import the lists of trades of TradingView among paths: the others"""
		import opswin
		return opswin.dropped(self, paths)

	def reopened(self):
		"""the app made active, as by a click on its Dock icon: this window
		to the front when no window of the app is shown (all minimized)"""
		popup = Qt.WindowType.Popup
		if any(w.isWindow() and w.isVisible() and not w.isMinimized() and (w.windowFlags() & popup) != popup
				for w in QApplication.topLevelWidgets()):
			return
		if self.isMinimized() or not self.isVisible():
			self.showNormal()
		self.raise_()
		self.activateWindow()

	def openedfiles(self, paths):
		"""files macOS asked to open (Open With, the Dock, the Share
		menu's shortcut, util/fileopen.py): lists of trades of TradingView
		are imported, images start a new trade with them as its graphs"""
		if self.isMinimized():
			self.showNormal()
		self.raise_()
		self.activateWindow()
		rest = self.droppedops(paths) or []
		exts = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
		imgs = [p for p in rest if p.lower().endswith(exts)]
		if not imgs:
			return
		if self.rb is None:
			QMessageBox.warning(self, "New Trade", "Open a roadbook first to add a trade with "
				+ ", ".join(os.path.basename(p) for p in imgs) + ".")
			return
		self.tradestbl.add_row(imgs)

	def dragEnterEvent(self, ev):
		from util import tvops
		md = ev.mimeData()
		if md.hasUrls() and any(tvops.ispositions(u.toLocalFile()) for u in md.urls() if u.isLocalFile()):
			ev.acceptProposedAction()
		else:
			ev.ignore()

	def dragMoveEvent(self, ev):
		self.dragEnterEvent(ev)

	def dropEvent(self, ev):
		md = ev.mimeData()
		paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []
		ev.acceptProposedAction()
		QTimer.singleShot(0, lambda: self.droppedops(paths))	# after the drop is over

	def choosedayjournal(self):
		import djdata
		cur = djdata.folder()
		p = QFileDialog.getExistingDirectory(self, "DayJournal Folder", cur if os.path.isdir(cur) else os.path.expanduser("~"))
		if p:
			djdata.setfolder(p)

	def featureschanged(self):
		"""the features of many trades changed"""
		self.tradestbl.refresh()
		cur = self.tradestbl.view.currentIndex()
		t = self.tradestbl.model.objat(cur.row()) if cur.isValid() else None
		if t is not None:
			self.selectedtrade(t)	# its features panel
		self.dirtiedTrades()

	def renamedFeature(self, oname, nname):
		if self.rb is None:
			return
		if oname is not None:
			self.rb.renfeature(oname, nname)
		# else is a new element
		self.dirtied()
		try:
			self.tradestbl.refresh()
			self.featchecks.set_items(self.rb.featureNames())
			if self.filterwindow is not None:
				self.filterwindow.refresh()
		except Exception as e:
			print(e, file=sys.stderr)
	def mkinstrumentstbl(self):
		return self.mknamestbl(instrumentexample(), lambda: Instrument(), self.renamedInstrument,
			lambda o: self.canremove("Instrument", o.instrument, self.rb.instrumentUsed), "instruments")
	def renamedInstrument(self, oname, nname):
		if self.rb is None:
			return
		if oname is not None:
			self.rb.reninstrument(oname, nname)
		self.dirtied()
		self.tradestbl.refresh()
		if self.filterwindow is not None:
			self.filterwindow.refresh()
	def mkcurrenciestbl(self):
		tbl = self.mknamestbl(currencyexample(), lambda: Currency(), self.renamedCurrency, name="currencies")
		tbl.addbutton("Update", "Set the rates from the euro's reference rates of today, "
			"published by the European Central Bank. Each rate is set as its forex pair says.", self.updaterates)
		return tbl

	def updaterates(self):
		if self.rb is None:
			return
		QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
		try:
			day, rates = fetchrates()
		except Exception as e:
			QApplication.restoreOverrideCursor()
			QMessageBox.warning(self, "Update", f"Can't get the rates from the ECB: {e}")
			return
		QApplication.restoreOverrideCursor()
		if not rates:
			QMessageBox.warning(self, "Update", "The ECB sent no rates.")
			return
		done, missing = self.rb.updaterates(rates)
		self.currenciestbl.refresh()
		self.dirtied()
		msg = f"Rates of {day} from the ECB set for {', '.join(done) or 'no currency'}."
		if missing:
			msg += f" No rate for {', '.join(missing)}."
		msg += " Recompute the euros of the trades listed (Edit menu) to use them."
		QMessageBox.information(self, "Update", msg)
	def renamedCurrency(self, oname, nname):
		if self.rb is None:
			return
		if oname is not None:
			self.rb.rencurrency(oname, nname)
		self.dirtied()
		self.instrumentstbl.refresh()

	def changedata(self, r):
		self.rb = r
		# a new roadbook starts unfiltered, but for the types hidden
		self.winfilter = self.quickfilter = None
		r.filteredtrades = self.shown(r.trades) if self.hiddentypes else None
		if self.filterwindow is not None:
			self.filterwindow.rb = r
			fw = self.filterwindow
			fw.text.blockSignals(True)
			fw.text.clear()
			fw.text.lasttext = ""
			fw.text.blockSignals(False)
			fw.savedbox.setCurrentIndex(0)
			fw.status.clear()
			fw.refresh()
		self.quicktext.blockSignals(True)
		self.quicktext.clear()
		self.quicktext.lasttext = ""
		self.quicktext.check()
		self.quicktext.timer.stop()
		self.quicktext.blockSignals(False)
		try:
			self.updateinfo()
			self.tradestbl.changedata(r.listedtrades(), r.trades)
			self.initialgroups()
			self.setupstbl.changedata(r.setups)
			self.featurestbl.changedata(r.features)
			self.instrumentstbl.changedata(r.instruments)
			self.currenciestbl.changedata(r.currencies)
			self.featchecks.set_items(self.rb.featureNames())
			self.updateTitle()
			if self.settingsdlg is not None:
				self.settingsdlg.refresh()
			self.updatetoday()
			self.refreshcalendar()
			if self.statswindow:	# it counted the old roadbook's trades
				self.statswindow.rb = r
				self.statswindow.plotchanged()
			if r.dir:
				addrecent(r.dir)
				self.menus.updaterecent()
		except Exception as e:
			print("failed: ", e, file=sys.stderr)
			traceback.print_exc()
		self.updateinfo()
		QTimer.singleShot(0, self.offerlost)	# left by a crash, once the window is up

	def closeEvent(self, ev):
		for g in [self.graphwindow] + list(imgwin.views):	# and its clones
			if g is not None and not g.keepdrawings("quitting"):
				ev.ignore()
				return
		if not self.mayleave("Quit"):
			ev.ignore()
			return
		ev.accept()
		# quit once this close is over: quitting inside it, while macOS is
		# ending the app, made it exit with PySide still tearing down
		# widgets, and crash (see rb.py)
		QTimer.singleShot(0, self.app.quit)
