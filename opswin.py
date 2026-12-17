#
# File ▸ Import Operations…: the trades of a TradingView list of trades
# or Tradovate's Performance.csv or Position History.csv (tvops.py), with
# the stops of the activity log or Orders.csv dropped with it
# (tvops.readall), to step through and pick those to import. Each one gone
# to is shown in DayJournal on its m1 chart, up to its exit, to be edited
# there: drawn on, its stop and target moved, its notes written; going to
# another one sends back the capture of its pane and its notes ("edited",
# see serve). The ones checked are added to the roadbook, each with
# that capture as its graph (or one of its m1 pane made then, when it
# wasn't edited) and its notes.
#
import dataclasses
import os
import re
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
	QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QStyledItemDelegate, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
	QProgressDialog, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout
)

import addedtrades
import djdata
import djlink
import query
from util import applink, tvops
from util.upath import samepath
from shiboken6 import isValid

HEADERS = ["", "#", "Date", "Dir", "In", "Out", "Entry", "Exit", "Points", "Result", "RoadBook", "Graph", "Setup", "Notes"]
RBCOL, GRAPHCOL, SETUPCOL, NOTESCOL = 10, 11, 12, 13
TAG = re.compile(r"\s*\((?:TV|TDV)#\d+\)\s*$")	# where a trade imported came from, ending its notes
GREEN, RED = QColor("#089981"), QColor("#f23645")

class SetupDelegate(QStyledItemDelegate):
	"""the Setup cells are edited with the setups of the roadbook, or a new one typed"""
	def __init__(self, win):
		super().__init__(win.table)
		self.win = win

	def createEditor(self, parent, option, index):
		box = QComboBox(parent)
		box.setEditable(True)
		box.addItems([""] + sorted(self.win.rb.setupNames(), key=str.lower))
		return box

	def setEditorData(self, box, index):
		box.setCurrentText(index.data() or "")

	def setModelData(self, box, model, index):
		model.setData(index, box.currentText().strip())

class OpsWindow(QDialog):
	def __init__(self, dwin, path, ops, bad=None):
		super().__init__(dwin)
		paths = path if isinstance(path, list) else [path]	# the list of trades, and those adding to it
		path = paths[0]
		self.dwin, self.ops, self.path = dwin, ops, path
		self.notes = {}		# {number: notes} written here or in DayJournal
		self.setups = {}	# {number: setup} picked for each one (else the one above the list)
		self.editing = False	# whether DayJournal was asked to edit them
		self.edited = {}	# {number: what DayJournal sent when done editing it}
		names = " + ".join(os.path.basename(p) for p in paths)
		self.setWindowTitle(f"Import Operations — {names}")
		self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		self.resize(980, 620)
		top = QVBoxLayout(self)
		info = QLabel(f"{len(ops)} trades in {names}" + (f" ({len(bad)} rows left out)" if bad else "")
			+ stopsinfo(ops)
			+ ". Going to one shows it in DayJournal, to draw on it and write its notes there; going to "
			"another one brings here a capture of its pane and its notes. Notes can be written here too (double "
			"click). Check those to import (Space) and Import Checked adds them.")
		info.setWordWrap(True)
		top.addWidget(info)
		opts = QHBoxLayout()
		opts.addWidget(QLabel("Times in:"))
		self.zonebox = QComboBox()
		for z in tvops.ZONES:
			self.zonebox.addItem(z or "this computer's time zone", z)
		try:
			data = djdata.candles(djdata.folder(), *tvops.span(ops)) if ops and djdata.folder() else None
		except (OSError, ValueError):
			data = None
		zone = tvops.guesszone(ops, data)
		if zone is not None:
			self.zonebox.setCurrentIndex(tvops.ZONES.index(zone))
		self.zonebox.setToolTip("the time zone of the account the file was exported from"
			+ ("; picked as the one where the prices are in DayJournal's candles" if zone is not None else ""))
		self.zonebox.currentIndexChanged.connect(lambda _: self.fill())
		opts.addWidget(self.zonebox)
		opts.addSpacing(16)
		opts.addWidget(QLabel("Setup:"))
		self.setupbox = QComboBox()
		self.setupbox.setEditable(True)
		self.setupbox.addItems([""] + sorted(self.rb.setupNames(), key=str.lower))
		self.setupbox.setMinimumWidth(160)
		self.setupbox.setToolTip("the setup of the trades imported, but for those with one of their own in the "
			"Setup column")
		self.setupbox.currentTextChanged.connect(lambda _: self.fill())
		opts.addWidget(self.setupbox)
		opts.addSpacing(16)
		opts.addWidget(QLabel("Type:"))
		self.typebox = QComboBox()
		types = query.tradetypes()
		deftype = ops[0].ttype() if ops else "D"
		for k in list(types) + ([deftype] if deftype not in types else []):
			self.typebox.addItem(f"{k} {types.get(k, '')}".strip(), k)
		self.typebox.setCurrentIndex(max(self.typebox.findData(deftype), 0))
		self.typebox.setToolTip("the type of the trades imported: paper trading is demo, "
			"Tradovate's trades real, by default")
		self.typebox.currentIndexChanged.connect(lambda _: self.fill())
		opts.addWidget(self.typebox)
		opts.addSpacing(16)
		self.capbox = QCheckBox("Captures from DayJournal")
		self.capbox.setChecked(True)
		self.capbox.setToolTip("each trade imported gets as its graph the capture made when it was edited "
			"in DayJournal, or one of its m1 pane there")
		opts.addWidget(self.capbox)
		self.showbox = QCheckBox("Show in DayJournal")
		self.showbox.setChecked(True)
		self.showbox.setToolTip("show each trade gone to in DayJournal's multi-TF view, to edit it there")
		opts.addWidget(self.showbox)
		opts.addStretch(1)
		top.addLayout(opts)

		self.table = QTableWidget(0, len(HEADERS))
		self.table.setHorizontalHeaderLabels(HEADERS)
		self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
		self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
		self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked	# only its notes can be
			| QAbstractItemView.EditTrigger.SelectedClicked | QAbstractItemView.EditTrigger.EditKeyPressed
			| QAbstractItemView.EditTrigger.AnyKeyPressed)
		self.table.verticalHeader().setVisible(False)
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
		self.table.horizontalHeader().setStretchLastSection(True)
		self.table.currentCellChanged.connect(lambda row, col, prow, pcol:
			self.went(row, col) if row != prow and col != 0 else None)	# its checkbox only checks it
		self.table.itemChanged.connect(self.notechanged)
		self.table.setItemDelegateForColumn(SETUPCOL, SetupDelegate(self))
		top.addWidget(self.table, 1)
		sc = QShortcut(QKeySequence(Qt.Key.Key_Space), self.table, self.togglecurrent)
		sc.setContext(Qt.ShortcutContext.WidgetShortcut)	# not while its notes are written

		btns = QHBoxLayout()
		self.prevbtn = QPushButton("◀ Previous")
		self.nextbtn = QPushButton("Next ▶")
		self.prevbtn.clicked.connect(lambda: self.step(-1))
		self.nextbtn.clicked.connect(lambda: self.step(1))
		allbtn, nonebtn = QPushButton("Check All"), QPushButton("Check None")
		allbtn.clicked.connect(lambda: self.checkall(True))
		nonebtn.clicked.connect(lambda: self.checkall(False))
		self.importbtn = QPushButton("Import Checked")
		self.importbtn.clicked.connect(self.importchecked)
		self.importbtn.setDefault(True)
		close = QPushButton("Close")
		close.clicked.connect(self.close)
		for b in (self.prevbtn, self.nextbtn, allbtn, nonebtn):
			btns.addWidget(b)
		btns.addStretch(1)
		self.status = QLabel("")
		btns.addWidget(self.status)
		btns.addWidget(self.importbtn)
		btns.addWidget(close)
		top.addLayout(btns)
		self.fill()

	@property
	def rb(self):
		return self.dwin.rb

	def zone(self):
		return self.zonebox.currentData() or ""

	def tradeof(self, o):
		"""the trade of operation o, as it would be imported (number 0)"""
		ed = self.edited.get(o.number) or {}
		o = dataclasses.replace(o, type=self.typebox.currentData(),
			stop=ed.get("sl") if ed.get("sl") is not None else o.stop,
			target=ed.get("tp") if ed.get("tp") is not None else o.target)
		t = tvops.totrade(o, self.rb, self.setupof(o), self.zone())
		notes = self.notes.get(o.number, "").strip()
		if notes:	# ended with where it came from
			t.notes = notes + " " + t.notes
		return t

	def setupof(self, o):
		"""the setup operation o gets: its own, that of its trade in the roadbook, or the one above the list"""
		if self.setups.get(o.number):
			return self.setups[o.number]
		t = tvops.totrade(o, self.rb, None, self.zone())
		have = tvops.known(t, self.rb.trades)
		if have and have.setup:
			return have.setup
		return self.setupbox.currentText().strip() or None

	def fill(self):
		"""the operations in the table, with whether the roadbook has them"""
		checked = {o.number for o, on in zip(self.ops, self.checks()) if on} if self.table.rowCount() else set()
		row = max(self.table.currentRow(), 0)
		self.table.blockSignals(True)
		self.table.setRowCount(len(self.ops))
		for i, o in enumerate(self.ops):
			t = self.tradeof(o)
			have = tvops.known(t, self.rb.trades)
			if have and o.number not in self.notes:	# its notes in the roadbook, to edit them
				self.notes[o.number] = TAG.sub("", have.notes or "").strip()
			pts = o.points()
			cells = ["", str(o.number), f"{t.datein:%a %d %b %Y}", "Long" if o.dir > 0 else "Short",
				f"{t.timein:%H:%M}", f"{t.timeout:%H:%M}" if t.timeout else "", f"{o.price:g}",
				f"{o.exitprice:g}" if o.exitprice is not None else "", f"{pts:+g}" if pts is not None else "",
				f"{o.pnl:+.2f}" if o.pnl is not None else "",
				f"trade {have.trade}" if have else "",
				(self.edited[o.number].get("tf") or "edited") if o.number in self.edited else "",
				t.setup or "", self.notes.get(o.number, "")]
			for k, text in enumerate(cells):
				it = QTableWidgetItem(text)
				if k == 0:
					it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
					it.setCheckState(Qt.CheckState.Checked if o.number in checked else Qt.CheckState.Unchecked)
					it.setToolTip(f"the roadbook has it as trade {have.trade}: checked, Import Checked updates its "
						"graph and notes there" if have else "checked, Import Checked adds it to the roadbook")
				if k in (1, 4, 5, 6, 7, 8, 9):
					it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
				if k in (8, 9) and pts:
					it.setForeground(GREEN if (o.pnl if o.pnl is not None else pts) > 0 else RED)
				if k not in (NOTESCOL, SETUPCOL):
					it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
				elif k == SETUPCOL:
					it.setToolTip("its setup: click to pick another one" + ("" if o.number in self.setups
						else " (that above the list, or of its trade in the roadbook)"))
				else:
					it.setToolTip("its notes: click or type to write them here; those written in DayJournal "
						"come here too")
				if k == GRAPHCOL and o.number in self.edited:
					it.setToolTip("edited in DayJournal: its capture is that of its " + text + " pane")
				self.table.setItem(i, k, it)
		self.table.blockSignals(False)
		if self.ops:
			self.table.setCurrentCell(min(row, len(self.ops) - 1), 1)
		self.counts()

	def notechanged(self, it):
		"""notes written in the table (or a box checked)"""
		if it.column() == 0:
			self.counts()
		if not (0 <= it.row() < len(self.ops)):
			return
		o = self.ops[it.row()]
		if it.column() == SETUPCOL:
			self.setups[o.number] = it.text().strip()
		if it.column() != NOTESCOL:
			return
		self.notes[o.number] = it.text().strip()
		if self.editing and it.row() == self.table.currentRow():	# the one DayJournal is editing: its notes there too
			djlink.notes(o.number, int(tvops.tolocal(o.at, self.zone()).timestamp()), self.notes[o.number])

	def rowof(self, number, at=None):
		"""the row of operation number (at, its entry in seconds since 1970, local), or None"""
		for i, o in enumerate(self.ops):
			if o.number == number:
				if at is not None and abs(tvops.tolocal(o.at, self.zone()).timestamp() - at) > 60:
					return None
				return i
		return None

	def edit(self, args):
		"""DayJournal left an operation edited there, going to another one
		(see tradeedit.py there), or it was asked for it (finish): its
		capture, notes, texts drawn, stop and target kept; the answer to
		send back"""
		row = self.rowof(args.get("trade"), args.get("at"))
		if row is None:
			return {"error": "That trade is not in RoadBook's Import Operations window (was it closed?)."}
		o = self.ops[row]
		self.edited[o.number] = args
		self.notes[o.number] = str(args.get("notes") or "").strip()
		self.fill()
		return {"ok": True}

	def setnotes(self, args):
		"""DayJournal left editing an operation without done: its notes"""
		row = self.rowof(args.get("trade"), args.get("at"))
		if row is None:
			return {"error": "That trade is not in RoadBook's Import Operations window."}
		self.notes[self.ops[row].number] = str(args.get("notes") or "").strip()
		it = self.table.item(row, NOTESCOL)
		if it is not None:
			self.table.blockSignals(True)
			it.setText(self.notes[self.ops[row].number])
			self.table.blockSignals(False)
		return {"ok": True}

	def checks(self):
		return [self.table.item(i, 0) is not None and self.table.item(i, 0).checkState() == Qt.CheckState.Checked
			for i in range(self.table.rowCount())]

	def counts(self):
		self.status.setText(f"{sum(self.checks())} checked")

	def togglecurrent(self):
		it = self.table.item(self.table.currentRow(), 0)
		if it is not None and it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
			it.setCheckState(Qt.CheckState.Unchecked if it.checkState() == Qt.CheckState.Checked else Qt.CheckState.Checked)
		self.counts()

	def checkall(self, on):
		"""check (or uncheck) all those the roadbook hasn't"""
		for i in range(self.table.rowCount()):
			it = self.table.item(i, 0)
			if self.table.item(i, RBCOL).text() == "" or not on:
				it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
		self.counts()

	def step(self, n):
		row = self.table.currentRow() + n
		if 0 <= row < self.table.rowCount():
			self.table.setCurrentCell(row, max(self.table.currentColumn(), 1))
		self.table.setFocus()

	def went(self, row, col=None):
		"""operation row was gone to: shown in DayJournal, to edit it there
		(in front, unless its notes were clicked, to write them here)"""
		self.counts()
		if not (0 <= row < len(self.ops)) or not self.showbox.isChecked():
			return
		o = self.ops[row]
		t = self.tradeof(o)
		t.trade = o.number
		self.editing = True
		why = djlink.goto(t, self.rb.findInstrument(t.instrument), position=True, edit=True,
			notes=self.notes.get(o.number) or None, focus=col != NOTESCOL)
		self.dwin.statusBar().showMessage(why or f"Trade {o.number} shown in DayJournal, to edit it there", 5000)

	def importchecked(self):
		"""add the trades checked to the roadbook, with their captures"""
		if self.editing:	# the one DayJournal is editing, as it is now
			got = djlink.finish()
			if got:
				self.edit(got)
		rows = [i for i, on in enumerate(self.checks()) if on]
		if not rows:
			QMessageBox.information(self, "Import Operations", "Check the trades to import first (Space checks the one selected).")
			return
		caps = self.capbox.isChecked()
		tmp = tempfile.mkdtemp(prefix="rb-ops-")
		prog = QProgressDialog("Importing…", "Stop", 0, len(rows), self)
		prog.setWindowModality(Qt.WindowModality.WindowModal)
		prog.setMinimumDuration(0)
		added, updated, done, why = [], [], [], None
		QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
		try:
			for n, i in enumerate(rows):
				if prog.wasCanceled():
					break
				prog.setValue(n)
				o = self.ops[i]
				t = self.tradeof(o)
				have = tvops.known(t, self.rb.trades)
				if have:	# its graph and notes updated, as edited
					if self.update(have, t, o, caps):
						updated.append(have)
					done.append(i)
					continue
				t.trade = self.rb.nextId()
				prog.setLabelText(f"Trade {o.number}, {t.datein:%d %b} {t.timein:%H:%M}…")
				QApplication.processEvents()
				ed = self.edited.get(o.number) or {}
				text = "\n".join(x for x in (self.notes.get(o.number), ed.get("texts")) if x)
				found = self.rb.featuresin(text, t.setup) if text else None
				if found:	# AutoFeatures, on its notes and the texts drawn
					t.has = set(t.has or ()) | found
				if caps and ed.get("graph") and os.path.exists(ed["graph"]):	# made when edited
					t.graf = [ed["graph"]]
				elif caps:
					path = os.path.join(tmp, f"op{o.number}.png")
					why = djlink.capture(t, self.rb.findInstrument(t.instrument), path, pane=True)
					if why is not None:
						why = f"No capture of trade {o.number} ({t.datein:%d %b} {t.timein:%H:%M}): {why}"
						break
					t.graf = [path]
				self.add(t)
				added.append(t)
				done.append(i)
			prog.setValue(len(rows))
		finally:
			QApplication.restoreOverrideCursor()
			prog.close()
		if added or updated:
			self.dwin.refreshnames()
			self.dwin.dirtiedTrades()
			self.dwin.tradestbl.selectobj((added or updated)[-1])
		for i in done:	# done with them
			self.table.item(i, 0).setCheckState(Qt.CheckState.Unchecked)
		self.fill()
		msg = f"{len(added)} trades imported" + (f": {added[0].trade} to {added[-1].trade}" if len(added) > 1 else
			f": {added[0].trade}" if added else "") + "."
		if updated:
			msg += f" {len(updated)} updated: " + ", ".join(str(x.trade) for x in updated) + "."
		if why:
			QMessageBox.warning(self, "Import Operations", msg + "\n\n" + why
				+ "\n\nStart DayJournal with the journal of the instrument, or uncheck Captures from DayJournal.")
		else:
			self.dwin.statusBar().showMessage(msg + " Save to keep them.", 8000)

	def add(self, t):
		add(self.dwin, t)

	def closeEvent(self, e):
		"""DayJournal stops editing them: what was drawn for them goes there"""
		if self.editing:
			self.editing = False
			djlink.finish(end=True)
		super().closeEvent(e)

	def update(self, have, t, o, caps):
		"""trade have of the roadbook is operation o (its trade t, as it would
		be imported): its notes, stop and target and graph as edited here or
		in DayJournal; whether it changed"""
		ed = self.edited.get(o.number) or {}
		notes = self.notes.get(o.number)
		was = (have.setup, have.notes, have.stop, have.tp, have.pricestop, have.pricetp, list(have.graf or []), set(have.has or ()))
		if notes is not None and notes != TAG.sub("", have.notes or "").strip():
			have.notes = t.notes
		if self.setups.get(o.number):
			have.setup = t.setup
		if ed.get("sl") is not None or ed.get("tp") is not None:
			have.stop, have.tp, have.pricestop, have.pricetp = t.stop, t.tp, t.pricestop, t.pricetp
		text = "\n".join(x for x in (notes, ed.get("texts")) if x)
		found = self.rb.featuresin(text, have.setup) if text else None
		if found:
			have.has = set(have.has or ()) | found
		if caps and ed.get("graph") and os.path.exists(ed["graph"]):	# in place of its first one
			have.graf = [ed["graph"]] + list(have.graf or [])[1:]	# into the roadbook when saved
		now = (have.setup, have.notes, have.stop, have.tp, have.pricestop, have.pricetp, list(have.graf or []), set(have.has or ()))
		if now != was:
			self.rb.dirty = True
			return True
		return False

def add(dwin, t):
	"""trade t into the roadbook of dwin and its table; its graphs are copied
	into the roadbook when it is saved (RoadBook.save), not before"""
	rb = dwin.rb
	rb.defaultsfortrade(t)
	addedtrades.note(rb, t, [])
	dwin.tradestbl.model.insertRows(dwin.tradestbl.model.rowCount(), trade=t)
	rb.dirty = True

def knownof(dwin, items):
	"""for each operation of items (dicts, see tvops.todict, times local),
	the number of its trade in the roadbook of dwin, or None"""
	if dwin.rb is None:
		return [None] * len(items)
	out = []
	for d in items:
		have = tvops.known(tvops.totrade(tvops.fromdict(d), dwin.rb), dwin.rb.trades)
		out.append(have.trade if have else None)
	return out

def importops(dwin, items, setup=None, roadbook=None):
	"""add the operations of items (dicts, see tvops.todict, times local,
	each with its capture at "graph", if any, and maybe its own "setup",
	"notes" and "texts", the texts drawn on its charts) to the roadbook of
	dwin, those it hasn't, with the features AutoFeatures finds in its
	notes and texts: {"added": [[number,
	trade]], "known": [[number, trade]], "saved": whether it was saved (when
	it had nothing else unsaved), "error"}; an error when roadbook, a
	folder, is given and is not the one open"""
	rb = dwin.rb
	if rb is None:
		return {"error": "RoadBook has no roadbook open."}
	if roadbook and rb.dir and not samepath(roadbook, rb.dir):
		return {"error": f"RoadBook has the roadbook {rb.dir} open, not {roadbook}: open that one there, or pick this one in DayJournal."}
	clean = not rb.dirty
	added, known = [], []
	for d in items:
		o = tvops.fromdict(d)
		t = tvops.totrade(o, rb, d.get("setup") or setup or None)
		if d.get("notes"):	# written in DayJournal, ended with where it came from
			t.notes = str(d["notes"]).strip() + " " + t.notes
		have = tvops.known(t, rb.trades)
		if have:
			known.append([o.number, have.trade])
			continue
		t.trade = rb.nextId()
		found = rb.featuresin("\n".join(str(x) for x in (d.get("notes"), d.get("texts")) if x), t.setup)
		if found:	# AutoFeatures, on its notes and the texts drawn on its charts
			t.has = set(t.has or ()) | found
		g = d.get("graph")
		if g and os.path.exists(g):
			t.graf = [g]
		add(dwin, t)
		added.append([o.number, t.trade])
	saved, wrong = False, []
	if added:
		dwin.refreshnames()
		dwin.dirtiedTrades()
		if clean and rb.dir:
			rb.save()
			wrong = addedtrades.settle(rb)	# no dialog here: DayJournal waits
			saved = True
		dwin.updateTitle()
		dwin.statusBar().showMessage(f"{len(added)} trades imported from DayJournal"
			+ ("" if saved else ": Save to keep them") + "".join(". " + w for w in wrong), 10000)
	return {"added": added, "known": known, "saved": saved}

def stopsinfo(ops):
	"""what the import window says of where the stops of ops came from"""
	first = sum(o.stopfrom == "first" for o in ops)
	last = sum(o.stopfrom == "last" for o in ops)
	return ((f"; {first} with the stop they were entered with" if first else "")
		+ (f"; {last} with their last stop, maybe moved" if last else ""))

def importoperations(dwin):
	"""File ▸ Import Operations…: ask for the CSVs (a list of trades, maybe
	with others adding to it: see tvops.readall) and open the window to pick its trades"""
	from PySide6.QtWidgets import QFileDialog
	if dwin.rb is None:
		return None
	paths, _ = QFileDialog.getOpenFileNames(dwin, "Import Operations", os.path.expanduser("~/Downloads"),
		"TradingView list of trades and activity log, Tradovate trades and orders (*.csv);;All files (*)")
	if not paths:
		return None
	w = None
	for g in groups(dwin, paths):
		w = openoperations(dwin, g)
	return w

def groups(dwin, paths):
	"""the groups of files of paths (tvops.groups), telling of those left out"""
	gs = tvops.groups(paths)
	if paths and not gs:
		QMessageBox.information(dwin, "Import Operations", "No list of trades in "
			+ ", ".join(os.path.basename(p) for p in paths)
			+ ". An activity log or an Orders.csv only adds the stops of the trades of one: drop them together.")
	return gs

def openoperations(dwin, path):
	"""the window of the trades of the CSV at path, or of a group of them (tvops.readall)"""
	paths = path if isinstance(path, list) else [path]
	try:
		ops, bad, _ = tvops.readall(paths)
	except (OSError, ValueError, UnicodeDecodeError) as e:
		QMessageBox.warning(dwin, "Import Operations", f"Can't read {os.path.basename(paths[0])}: {e}")
		return None
	if not ops:
		QMessageBox.information(dwin, "Import Operations", f"No trades in {os.path.basename(paths[0])}.")
		return None
	w = OpsWindow(dwin, paths, ops, bad)
	w.show()
	dwin.opswin = w
	return w

def dropped(dwin, paths):
	"""open the lists of trades among paths, dropped on the window, each
	with those adding to it: the paths that are none of them"""
	ops = [p for p in paths if tvops.ispositions(p)]
	if not ops or dwin.rb is None:
		return paths
	for g in groups(dwin, ops):
		dwin.opswin = openoperations(dwin, g)
	return [p for p in paths if p not in ops]

# ---------------------------------------------------------------- from DayJournal

SERVER = applink.RB	# DayJournal sends the trades it picked here (link.py there)

def serve(dwin):
	"""answer DayJournal's requests (util/applink.py) for dwin: known (the
	numbers of the trades that are those of items, and the roadbook open),
	import (add the trades of items), open (open a roadbook) and show (come to
	the front); the
	server, or None if another RoadBook listens"""
	def answer(verb, args):
		if verb == "known":
			return {"known": knownof(dwin, args.get("items") or []), "roadbook": dwin.rb.dir if dwin.rb else None}
		if verb == "import":
			return importops(dwin, args.get("items") or [], args.get("setup"), args.get("roadbook"))
		if verb == "open":
			return openroadbook(dwin, args.get("roadbook"))
		if verb == "show":	# from DayJournal's helper in the menu bar (bgfeed.py there)
			if dwin.isMinimized():
				dwin.showNormal()
			dwin.raise_()
			dwin.activateWindow()
			return None
		if verb == "edited":	# done editing one of the import window in DayJournal
			w = getattr(dwin, "opswin", None)
			if w is None or not isValid(w) or not w.isVisible():
				return {"error": "RoadBook's Import Operations window is not open."}
			return w.edit(args)
		if verb == "notes":	# the notes written in DayJournal for one it left without done
			w = getattr(dwin, "opswin", None)
			if w is None or not isValid(w) or not w.isVisible():
				return {"error": "RoadBook's Import Operations window is not open."}
			return w.setnotes(args)
		return "failed"
	return applink.serve(SERVER, dwin, answer)

def openroadbook(dwin, path):
	"""open the roadbook at path in dwin, unless it is open: None, or {"error": why}"""
	from data import RoadBook
	if not path or not RoadBook.isRoadBook(path):
		return {"error": f"{path} is not a roadbook"}
	if dwin.rb is not None and dwin.rb.dir and samepath(dwin.rb.dir, path):
		return None
	rb = RoadBook()
	rb.load(path)
	dwin.changedata(rb)
	return None
