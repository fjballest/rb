#
# File ▸ Import Operations…: the trades of a TradingView list of trades
# (tvops.py), to step through and pick those to import. Each one gone to is
# shown in DayJournal's multi-TF view, up to its exit; the ones checked are
# added to the roadbook, each with a capture of that view as its graph.
#
import os
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
	QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
	QProgressDialog, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout
)

import djdata
import djlink
import tvops

HEADERS = ["", "#", "Date", "Dir", "In", "Out", "Entry", "Exit", "Points", "Result", "RoadBook"]
GREEN, RED = QColor("#089981"), QColor("#f23645")

class OpsWindow(QDialog):
	def __init__(self, dwin, path, ops, bad=None):
		super().__init__(dwin)
		self.dwin, self.ops, self.path = dwin, ops, path
		self.setWindowTitle(f"Import Operations — {os.path.basename(path)}")
		self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		self.resize(980, 620)
		top = QVBoxLayout(self)
		info = QLabel(f"{len(ops)} trades in {os.path.basename(path)}" + (f" ({len(bad)} rows left out)" if bad else "")
			+ ". Going to one shows it in DayJournal, in its multi-TF view; check those to import (Space) "
			"and Import Checked adds them, with a capture of that view.")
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
		self.zonebox.setToolTip("the time zone of the TradingView account the file was exported from"
			+ ("; picked as the one where the prices are in DayJournal's candles" if zone is not None else ""))
		self.zonebox.currentIndexChanged.connect(lambda _: self.fill())
		opts.addWidget(self.zonebox)
		opts.addSpacing(16)
		opts.addWidget(QLabel("Setup:"))
		self.setupbox = QComboBox()
		self.setupbox.setEditable(True)
		self.setupbox.addItems([""] + sorted(self.rb.setupNames(), key=str.lower))
		self.setupbox.setMinimumWidth(160)
		self.setupbox.setToolTip("the setup of the trades imported (it can be changed later in each one)")
		opts.addWidget(self.setupbox)
		opts.addSpacing(16)
		self.capbox = QCheckBox("Captures from DayJournal")
		self.capbox.setChecked(True)
		self.capbox.setToolTip("each trade imported gets a capture of DayJournal's multi-TF view of it as its graph")
		opts.addWidget(self.capbox)
		self.showbox = QCheckBox("Show in DayJournal")
		self.showbox.setChecked(True)
		self.showbox.setToolTip("show each trade gone to in DayJournal's multi-TF view")
		opts.addWidget(self.showbox)
		opts.addStretch(1)
		top.addLayout(opts)

		self.table = QTableWidget(0, len(HEADERS))
		self.table.setHorizontalHeaderLabels(HEADERS)
		self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
		self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
		self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
		self.table.verticalHeader().setVisible(False)
		self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
		self.table.horizontalHeader().setStretchLastSection(True)
		self.table.currentCellChanged.connect(lambda row, *_: self.went(row))
		top.addWidget(self.table, 1)
		QShortcut(QKeySequence(Qt.Key.Key_Space), self.table, self.togglecurrent)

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
		return tvops.totrade(o, self.rb, self.setupbox.currentText().strip() or None, self.zone())

	def fill(self):
		"""the operations in the table, with whether the roadbook has them"""
		checked = {o.number for o, on in zip(self.ops, self.checks()) if on} if self.table.rowCount() else set()
		row = max(self.table.currentRow(), 0)
		self.table.blockSignals(True)
		self.table.setRowCount(len(self.ops))
		for i, o in enumerate(self.ops):
			t = self.tradeof(o)
			have = tvops.known(t, self.rb.trades)
			pts = o.points()
			cells = ["", str(o.number), f"{t.datein:%a %d %b %Y}", "Long" if o.dir > 0 else "Short",
				f"{t.timein:%H:%M}", f"{t.timeout:%H:%M}" if t.timeout else "", f"{o.price:g}",
				f"{o.exitprice:g}" if o.exitprice is not None else "", f"{pts:+g}" if pts is not None else "",
				f"{o.pnl:+.2f}" if o.pnl is not None else "", f"trade {have.trade}" if have else ""]
			for k, text in enumerate(cells):
				it = QTableWidgetItem(text)
				if k == 0:
					it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
					it.setCheckState(Qt.CheckState.Checked if o.number in checked and not have else Qt.CheckState.Unchecked)
					if have:
						it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
						it.setToolTip("the roadbook has it already")
				if k in (1, 4, 5, 6, 7, 8, 9):
					it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
				if k in (8, 9) and pts:
					it.setForeground(GREEN if (o.pnl if o.pnl is not None else pts) > 0 else RED)
				self.table.setItem(i, k, it)
		self.table.blockSignals(False)
		if self.ops:
			self.table.setCurrentCell(min(row, len(self.ops) - 1), 1)
		self.counts()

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
		for i in range(self.table.rowCount()):
			it = self.table.item(i, 0)
			if it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
				it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
		self.counts()

	def step(self, n):
		row = self.table.currentRow() + n
		if 0 <= row < self.table.rowCount():
			self.table.setCurrentCell(row, max(self.table.currentColumn(), 1))
		self.table.setFocus()

	def went(self, row):
		"""operation row was gone to: shown in DayJournal"""
		self.counts()
		if not (0 <= row < len(self.ops)) or not self.showbox.isChecked():
			return
		o = self.ops[row]
		t = self.tradeof(o)
		t.trade = o.number
		why = djlink.goto(t, self.rb.findInstrument(t.instrument), multitf=True)
		self.dwin.statusBar().showMessage(why or f"Trade {o.number} shown in DayJournal", 5000)

	def importchecked(self):
		"""add the trades checked to the roadbook, with their captures"""
		rows = [i for i, on in enumerate(self.checks()) if on]
		if not rows:
			QMessageBox.information(self, "Import Operations", "Check the trades to import first (Space checks the one selected).")
			return
		caps = self.capbox.isChecked()
		tmp = tempfile.mkdtemp(prefix="rb-ops-")
		prog = QProgressDialog("Importing…", "Stop", 0, len(rows), self)
		prog.setWindowModality(Qt.WindowModality.WindowModal)
		prog.setMinimumDuration(0)
		added, why = [], None
		QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
		try:
			for n, i in enumerate(rows):
				if prog.wasCanceled():
					break
				prog.setValue(n)
				o = self.ops[i]
				t = self.tradeof(o)
				if tvops.known(t, self.rb.trades):
					continue
				t.trade = self.rb.nextId()
				prog.setLabelText(f"Trade {o.number}, {t.datein:%d %b} {t.timein:%H:%M}…")
				QApplication.processEvents()
				if caps:
					path = os.path.join(tmp, f"op{o.number}.png")
					why = djlink.capture(t, self.rb.findInstrument(t.instrument), path)
					if why is not None:
						why = f"No capture of trade {o.number} ({t.datein:%d %b} {t.timein:%H:%M}): {why}"
						break
					t.graf = [path]
				self.add(t)
				added.append(t)
			prog.setValue(len(rows))
		finally:
			QApplication.restoreOverrideCursor()
			prog.close()
		if added:
			self.dwin.refreshnames()
			self.dwin.dirtiedTrades()
			self.dwin.tradestbl.selectobj(added[-1])
		self.fill()
		msg = f"{len(added)} trades imported" + (f": {added[0].trade} to {added[-1].trade}" if len(added) > 1 else
			f": {added[0].trade}" if added else "") + "."
		if why:
			QMessageBox.warning(self, "Import Operations", msg + "\n\n" + why
				+ "\n\nStart DayJournal with the journal of the instrument, or uncheck Captures from DayJournal.")
		else:
			self.dwin.statusBar().showMessage(msg + " Save to keep them.", 8000)

	def add(self, t):
		add(self.dwin, t)

def add(dwin, t):
	"""trade t into the roadbook of dwin and its table, its graphs copied to the roadbook"""
	rb = dwin.rb
	rb.defaultsfortrade(t)
	for e in rb.storegraphs(t) if t.graf else []:
		print(e)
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

def sameroadbook(a, b):
	return os.path.realpath(os.path.expanduser(a)) == os.path.realpath(os.path.expanduser(b))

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
	if roadbook and rb.dir and not sameroadbook(roadbook, rb.dir):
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
	saved = False
	if added:
		dwin.refreshnames()
		dwin.dirtiedTrades()
		if clean and rb.dir:
			rb.save()
			saved = True
		dwin.updateTitle()
		dwin.statusBar().showMessage(f"{len(added)} trades imported from DayJournal"
			+ ("" if saved else ": Save to keep them"), 10000)
	return {"added": added, "known": known, "saved": saved}

def importoperations(dwin):
	"""File ▸ Import Operations…: ask for the CSV and open the window to pick its trades"""
	from PySide6.QtWidgets import QFileDialog
	if dwin.rb is None:
		return None
	path, _ = QFileDialog.getOpenFileName(dwin, "Import Operations", os.path.expanduser("~/Downloads"),
		"TradingView list of trades (*.csv);;All files (*)")
	if not path:
		return None
	return openoperations(dwin, path)

def openoperations(dwin, path):
	try:
		ops, bad = tvops.read(path)
	except (OSError, ValueError, UnicodeDecodeError) as e:
		QMessageBox.warning(dwin, "Import Operations", f"Can't read {os.path.basename(path)}: {e}")
		return None
	if not ops:
		QMessageBox.information(dwin, "Import Operations", f"No trades in {os.path.basename(path)}.")
		return None
	w = OpsWindow(dwin, path, ops, bad)
	w.show()
	return w

def dropped(dwin, paths):
	"""open the lists of trades among paths, dropped on the window: the
	paths that are not one"""
	rest = []
	for p in paths:
		if tvops.ispositions(p) and dwin.rb is not None:
			dwin.opswin = openoperations(dwin, p)
		else:
			rest.append(p)
	return rest

# ---------------------------------------------------------------- from DayJournal

SERVER = "RoadBook-ops"	# DayJournal sends the lists of trades dropped on it here (link.py there)
FLAG = "--operations"

def serve(dwin):
	"""listen for lists of trades to import, {"operations": path} a line,
	and open each in dwin; the server, or None if another RoadBook listens"""
	import json
	from PySide6.QtCore import QTimer
	from PySide6.QtNetwork import QLocalServer, QLocalSocket
	probe = QLocalSocket()
	probe.connectToServer(SERVER)
	if probe.waitForConnected(200):
		probe.abort()
		return None
	QLocalServer.removeServer(SERVER)	# one left by a RoadBook that crashed
	srv = QLocalServer(dwin)
	if not srv.listen(SERVER):
		return None

	def accept():
		while srv.hasPendingConnections():
			s = srv.nextPendingConnection()
			buf = bytearray()

			def read(s=s, buf=buf):
				buf.extend(bytes(s.readAll()))
				if b"\n" not in buf:
					return
				try:
					r = json.loads(bytes(buf).split(b"\n")[0])
				except ValueError:
					r = None
				if isinstance(r, dict) and isinstance(r.get("known"), list):	# answered at once, as JSON
					answer = json.dumps({"known": knownof(dwin, r["known"]), "roadbook": dwin.rb.dir if dwin.rb else None})	# and the one open
				elif isinstance(r, dict) and isinstance(r.get("import"), list):
					try:
						answer = json.dumps(importops(dwin, r["import"], r.get("setup"), r.get("roadbook")))
					except Exception as e:	# a bug: said, not hidden
						answer = json.dumps({"error": f"RoadBook could not import them: {e}"})
				else:
					answer = "ok"
				s.write((answer + "\n").encode("utf-8"))
				s.flush()
				s.disconnectFromServer()
				if isinstance(r, dict) and isinstance(r.get("operations"), str):
					QTimer.singleShot(0, lambda p=r["operations"]: opened(dwin, p))
			s.readyRead.connect(read)
	srv.newConnection.connect(accept)
	return srv

IMPORTFLAG = "--import"
RBFLAG = "--roadbook"	# the roadbook to open, instead of the last one (DayJournal starts it so)

def importfile(dwin, path):
	"""import the operations in the JSON file at path ({"import": [...],
	"setup": ...}, as sent on the socket), as DayJournal starts RoadBook to"""
	import json
	try:
		with open(path, encoding="utf-8") as f:
			r = json.load(f)
		res = importops(dwin, r.get("import") or [], r.get("setup"))	# it was started with that roadbook
	except (OSError, ValueError) as e:
		res = {"error": str(e)}
	if res.get("error"):
		QMessageBox.warning(dwin, "Import Operations", res["error"])
	return res

def opened(dwin, path):
	"""open the list of trades at path, sent by DayJournal or given with --operations"""
	dwin.raise_()
	dwin.activateWindow()
	if dwin.rb is None:
		QMessageBox.information(dwin, "Import Operations", f"Open a roadbook to import {os.path.basename(path)}.")
		return
	dwin.opswin = openoperations(dwin, path)
	if dwin.opswin is not None:
		dwin.opswin.raise_()
		dwin.opswin.activateWindow()
