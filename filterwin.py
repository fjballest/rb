#
# The filter window and the text box for filter expressions (query.py).
# The window's lists and dates write their part of the expression, and
# editing the expression updates them, so the expression is the filter:
# what is saved with a name, and what the trades tab's box takes too.
#
from datetime import date

from PySide6.QtCore import QDate, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
	QCheckBox, QComboBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
	QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
	QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget
)

import query
from data import Dir, Result

WDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOURS = [f"{h}" for h in range(0, 24)]

TEXTTIP = ("<p>Show the trades matching this expression.</p>"
	"<p><b>Words</b> are looked for in the notes and the features, ignoring case "
	"(a final s is optional, <b>*</b> is any letters). Terms one after another must "
	"all hold, <b>|</b> means or, <b>!</b> means not, and parentheses group: "
	"<code>(a b) | !(c d)</code>.</p>"
	"<p><b>key:value</b> or <b>key:[a, b, c]</b> asks for a trade whose key is one of "
	"the values: <code>setup:[ICT, Rebote] !instrument:DAX</code>. Keys: "
	"<b>instrument</b> (i), <b>setup</b> (s), <b>feature</b> (f), <b>tag</b> (t, or "
	"<code>#word</code>: a #tag in the notes or the name of the trade's type), "
	"<b>type</b> (D, demo...), <b>dir</b> (Long, Short), <b>result</b> (OK, KO, Neutral), "
	"<b>day</b> (Mon...Fri), <b>hour</b> (9 or 9-11), <b>since</b> and <b>until</b> "
	"(yymmdd or yyyy-mm-dd).</p>"
	"<p><b>@name</b> is the filter saved as name.</p><p>Empty: no filter.</p>")

class TextFilterEdit(QLineEdit):
	"""a line edit for a filter expression (query.Query). A bad expression
	is shown in red with the reason in the tooltip. edited is emitted with
	the text, shortly after the user stops typing, whenever it is valid.
	mkquery(text) makes the Query, knowing the roadbook's names."""
	edited = Signal(str)

	def __init__(self, parent=None, delay=300, mkquery=None):
		super().__init__(parent)
		self.mkquery = mkquery or query.Query
		self.setPlaceholderText("words, key:[a, b], | or, ! not, ( ), @saved")
		self.setClearButtonEnabled(True)
		self.setToolTip(TEXTTIP)
		self.timer = QTimer(self)
		self.timer.setSingleShot(True)
		self.timer.setInterval(delay)
		self.timer.timeout.connect(self.changed)
		self.textChanged.connect(self.check)
		self.lasttext = ""

	def error(self):
		"""why the expression is wrong, or None"""
		try:
			self.mkquery(self.text())
		except ValueError as e:
			return str(e)
		return None

	def check(self):
		err = self.error()
		self.setStyleSheet("QLineEdit { color: #c62828; }" if err else "")
		self.setToolTip(f"<p><b>{err}</b></p>{TEXTTIP}" if err else TEXTTIP)
		if err is None:
			self.timer.start()
		else:
			self.timer.stop()

	def changed(self):
		t = self.text().strip()
		if self.error() is None and t != self.lasttext:
			self.lasttext = t
			self.edited.emit(t)

	def settext(self, t):
		"""set the text, emitting edited at once if it is new and valid"""
		self.setText(t)
		self.timer.stop()
		self.changed()

	def keyPressEvent(self, ev):
		if ev.key() == Qt.Key_Escape and self.text():
			self.clear()
			ev.accept()
			return
		super().keyPressEvent(ev)

# the states of a value in a ChoicePopup
NONE, YES, NO = 0, 1, 2
MARKS = {NONE: "    ", YES: "✓  ", NO: "✗  "}

class ChoicePopup(QFrame):
	"""a list of values to pick, shown under a button until a click
	outside it. A click on a value cycles it: ✓ (the trade must have it, or
	be one of those), ✗ (it must not), and back to neither."""
	changed = Signal(list, list)	# the values ✓ and ✗

	def __init__(self, title, multi, parent=None):
		super().__init__(parent, Qt.WindowType.Popup)
		self.setFrameShape(QFrame.Shape.StyledPanel)
		self.states = {}
		lay = QVBoxLayout(self)
		lay.setContentsMargins(6, 6, 6, 6)
		how = "must have" if multi else "is one of"
		hint = QLabel(f"<b>{title}</b><br><small>click: ✓ {how}, ✗ must not, "
			"again: neither</small>")
		lay.addWidget(hint)
		self.list = QListWidget()
		self.list.itemClicked.connect(self.clicked)
		self.list.setMinimumWidth(180)
		lay.addWidget(self.list)
		row = QHBoxLayout()
		for text, st in (("All ✓", YES), ("All ✗", NO), ("Clear", NONE)):
			b = QPushButton(text)
			b.setAutoDefault(False)
			b.clicked.connect(lambda _=False, st=st: self.setall(st))
			row.addWidget(b)
		lay.addLayout(row)

	def setvalues(self, values, yes, no):
		self.states = {v: NONE for v in values}
		for v in yes:
			self.states[v] = YES
		for v in no:
			self.states[v] = NO
		self.fill()

	def fill(self):
		self.list.clear()
		for v, st in self.states.items():
			it = QListWidgetItem(MARKS[st] + v)
			it.setData(Qt.ItemDataRole.UserRole, v)
			if st == YES:
				it.setForeground(QColor("darkgreen"))
			elif st == NO:
				it.setForeground(QColor("darkred"))
			self.list.addItem(it)
		n = min(max(len(self.states), 3), 18)
		self.list.setFixedHeight(n * self.list.sizeHintForRow(0) + 6 if self.states else 60)

	def picked(self):
		yes = [v for v, s in self.states.items() if s == YES]
		no = [v for v, s in self.states.items() if s == NO]
		return yes, no

	def clicked(self, it):
		v = it.data(Qt.ItemDataRole.UserRole)
		self.states[v] = (self.states[v] + 1) % 3
		row = self.list.row(it)
		self.fill()
		self.list.setCurrentRow(row)
		self.changed.emit(*self.picked())

	def setall(self, st):
		for v in self.states:
			self.states[v] = st
		self.fill()
		self.changed.emit(*self.picked())

class ChoiceButton(QToolButton):
	"""a button naming a key and what is picked for it, opening its popup"""
	picked = Signal(str, list, list)	# key, values ✓ and ✗

	def __init__(self, title, key, parent=None):
		super().__init__(parent)
		self.title = title
		self.key = key
		self.values = []
		self.yes, self.no = [], []
		self.popup = ChoicePopup(title, key in query.MULTI, self)
		self.popup.changed.connect(self.popupchanged)
		self.clicked.connect(self.open)
		self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
		self.relabel()

	def setvalues(self, values):
		self.values = list(values)

	def setstate(self, yes, no):
		self.yes, self.no = list(yes), list(no)
		self.relabel()

	def relabel(self):
		parts = [*self.yes, *("!" + v for v in self.no)]
		txt = ", ".join(parts)
		if len(txt) > 40:
			txt = txt[:38] + "…"
		self.setText(f"{txt or 'any'}  ▾")
		f = self.font()
		f.setBold(bool(parts))
		self.setFont(f)
		self.setToolTip(f"{self.title}: " + (", ".join(parts) if parts else "any"))

	def open(self):
		# the values the expression names but the roadbook has not are kept
		vals = list(self.values) + [v for v in self.yes + self.no if v not in self.values]
		self.popup.setvalues(vals, self.yes, self.no)
		self.popup.adjustSize()
		self.popup.move(self.mapToGlobal(QPoint(0, self.height())))
		self.popup.show()

	def popupchanged(self, yes, no):
		self.yes, self.no = yes, no
		self.relabel()
		self.picked.emit(self.key, yes, no)

class FilterWindow(QMainWindow):
	"""edits the filter of the trades; filterChanged is emitted with the
	new query.Query, or None for no filter"""
	filterChanged = Signal(object)
	savedChanged = Signal()	# a filter was saved or deleted

	def __init__(self, rb, parent=None):
		super().__init__(parent)
		self.rb = rb
		self.setWindowTitle("Filter")
		self.syncing = False

		# saved filters
		self.savedbox = QComboBox()
		self.savedbox.setMinimumWidth(160)
		self.savedbox.setToolTip("the filters saved: pick one to use it")
		self.savedbox.activated.connect(self.pickedsaved)
		b_save = QPushButton("Save…")
		b_save.setToolTip("save the expression with a name, to use it again (also as @name)")
		b_save.clicked.connect(self.savefilter)
		self.b_del = QPushButton("Delete")
		self.b_del.setToolTip("delete the saved filter picked")
		self.b_del.clicked.connect(self.deletefilter)
		b_clr = QPushButton("Clear")
		b_clr.setToolTip("no filter: every trade is listed")
		b_clr.clicked.connect(self.clear)
		top = QHBoxLayout()
		top.addWidget(QLabel("Saved"))
		top.addWidget(self.savedbox)
		top.addWidget(b_save)
		top.addWidget(self.b_del)
		top.addStretch()
		top.addWidget(b_clr)

		self.text = TextFilterEdit(mkquery=self.mkquery)
		self.text.setMinimumWidth(480)
		self.text.edited.connect(self.textedited)
		self.text.textChanged.connect(self.typed)
		self.text.returnPressed.connect(self.apply)
		t_layout = QHBoxLayout()
		t_layout.addWidget(QLabel("Filter"))
		t_layout.addWidget(self.text, 1)

		self.buttons = {}
		grid = QGridLayout()
		keys = [("Instrument", "instrument"), ("Setup", "setup"), ("Type", "type"),
			("Direction", "dir"), ("Result", "result"),
			("Features", "feature"), ("Tags", "tag"), ("Day", "day"), ("Hour", "hour")]
		for i, (title, key) in enumerate(keys):
			b = ChoiceButton(title, key)
			b.picked.connect(self.picked)
			b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
			self.buttons[key] = b
			r, c = i % 5, 2 * (i // 5)
			grid.addWidget(QLabel(title), r, c, Qt.AlignmentFlag.AlignRight)
			grid.addWidget(b, r, c + 1)
		grid.setColumnStretch(1, 1)
		grid.setColumnStretch(3, 1)

		self.since = QCheckBox("Since")
		self.sincedate = QDateEdit(calendarPopup=True)
		self.until = QCheckBox("Until")
		self.untildate = QDateEdit(calendarPopup=True)
		td = date.today()
		for c, d in ((self.since, self.sincedate), (self.until, self.untildate)):
			d.setDisplayFormat("yyyy-MM-dd")
			d.setDate(QDate(td.year, td.month, td.day))
			c.toggled.connect(self.datepicked)
			d.dateChanged.connect(self.datepicked)
		dates = QHBoxLayout()
		dates.addWidget(self.since)
		dates.addWidget(self.sincedate)
		dates.addSpacing(12)
		dates.addWidget(self.until)
		dates.addWidget(self.untildate)
		dates.addStretch()

		self.status = QLabel()
		self.status.setWordWrap(True)

		container = QWidget()
		layout = QVBoxLayout(container)
		layout.addLayout(top)
		layout.addLayout(t_layout)
		layout.addLayout(grid)
		layout.addLayout(dates)
		layout.addWidget(self.status)
		layout.addStretch()
		self.setCentralWidget(container)
		self.refresh()

	# ---- the roadbook's names

	def mkquery(self, text):
		if self.rb is None:
			return query.Query(text, saved=query.savedfilters(), types=query.tradetypes())
		return query.Query(text, known=query.known(self.rb), saved=query.savedfilters(),
			types=query.tradetypes())

	def refresh(self):
		"""the roadbook or its names changed"""
		types = query.tradetypes()
		vals = {"dir": [d.name for d in Dir], "result": [r.name for r in Result],
			"day": WDAYS, "hour": HOURS, "type": list(types)}
		if self.rb is not None:
			vals.update({"instrument": self.rb.instrumentNames(), "setup": self.rb.setupNames(),
				"feature": self.rb.featureNames(), "tag": self.rb.tagNames() + list(types.values())})
		for key, b in self.buttons.items():
			b.setvalues(vals.get(key, []))
		self.fillsaved()
		self.text.check()
		self.syncfromtext()
	# old names
	refreshInstruments = refreshFeatures = refreshSetups = refresh

	def fillsaved(self, current=None):
		cur = current if current is not None else self.savedbox.currentText()
		self.savedbox.blockSignals(True)
		self.savedbox.clear()
		self.savedbox.addItem("")
		names = sorted(query.savedfilters(), key=str.casefold)
		self.savedbox.addItems(names)
		self.savedbox.setCurrentIndex(max(self.savedbox.findText(cur), 0))
		self.savedbox.blockSignals(False)
		self.b_del.setEnabled(bool(self.savedbox.currentText()))

	# ---- lists and dates <-> expression

	def picked(self, key, yes, no):
		try:
			t = query.setkey(self.text.text(), key, yes, no)
		except ValueError as e:
			self.status.setText(f"<span style='color:#c62828'>Fix the expression first: {e}</span>")
			return
		self.syncing = True
		self.text.settext(t)
		self.syncing = False

	def datepicked(self):
		if self.syncing:
			return
		try:
			t = self.text.text()
			t = query.setdate(t, "since", self.sincedate.date().toPython() if self.since.isChecked() else None)
			t = query.setdate(t, "until", self.untildate.date().toPython() if self.until.isChecked() else None)
		except ValueError as e:
			self.status.setText(f"<span style='color:#c62828'>Fix the expression first: {e}</span>")
			return
		self.syncing = True
		self.text.settext(t)
		self.syncing = False

	def typed(self):
		if self.savedbox.currentText():
			saved = query.savedfilters().get(self.savedbox.currentText())
			if saved != self.text.text().strip():
				self.savedbox.setCurrentIndex(0)
				self.b_del.setEnabled(False)

	def syncfromtext(self):
		"""show in the lists and dates what the expression says"""
		t = self.text.text()
		try:
			states = {k: query.keystate(t, k) for k in self.buttons}
			since = query.datestate(t, "since")
			until = query.datestate(t, "until")
		except ValueError:
			return
		for k, b in self.buttons.items():
			b.setstate(*states[k])
		was = self.syncing
		self.syncing = True
		for c, d, v in ((self.since, self.sincedate, since), (self.until, self.untildate, until)):
			c.setChecked(v is not None)
			if v is not None:
				d.setDate(QDate(v.year, v.month, v.day))
		self.syncing = was

	def textedited(self, t):
		if not self.syncing:
			self.syncfromtext()
		self.apply()

	# ---- filtering

	def apply(self):
		err = self.text.error()
		if err:
			self.status.setText(f"<span style='color:#c62828'>{err}</span>")
			return
		t = self.text.text().strip()
		q = self.mkquery(t) if t else None
		if self.rb is not None:
			n = len(q.apply(self.rb.trades)) if q else len(self.rb.trades)
			self.status.setText(f"{n} of {len(self.rb.trades)} trades")
		self.filterChanged.emit(q)

	def clear(self):
		self.savedbox.setCurrentIndex(0)
		self.text.settext("")
		self.syncfromtext()
		self.apply()

	def nofilter(self):
		self.clear()

	def setexpr(self, t):
		"""filter with the expression t"""
		self.text.settext(t)
		self.syncfromtext()
		self.apply()

	# ---- saved filters

	def pickedsaved(self, i):
		name = self.savedbox.itemText(i)
		self.b_del.setEnabled(bool(name))
		if name:
			self.setexpr(query.savedfilters().get(name, ""))
			self.savedbox.setCurrentIndex(self.savedbox.findText(name))

	def savefilter(self):
		t = self.text.text().strip()
		err = self.text.error()
		if not t or err:
			QMessageBox.information(self, "Save Filter", f"Nothing to save: {err}" if err
				else "Write or pick a filter first.")
			return
		name, ok = QInputDialog.getText(self, "Save Filter", "Name:", text=self.savedbox.currentText())
		name = "".join(c for c in (name or "") if c.isalnum() or c in "-_.")
		if not ok or not name:
			return
		d = query.savedfilters()
		if name in d and d[name] != t:
			r = QMessageBox.question(self, "Save Filter", f"Replace the filter {name}?")
			if r != QMessageBox.StandardButton.Yes:
				return
		d[name] = t
		query.savefilters(d)
		self.fillsaved(name)
		self.savedChanged.emit()

	def deletefilter(self):
		name = self.savedbox.currentText()
		if not name:
			return
		d = query.savedfilters()
		users = [n for n, e in d.items() if n != name and ("@" + name) in e]
		if users:
			QMessageBox.warning(self, "Delete Filter", f"{', '.join(users)} use{'s' if len(users) == 1 else ''} @{name}.")
			return
		d.pop(name, None)
		query.savefilters(d)
		self.fillsaved("")
		self.savedChanged.emit()
