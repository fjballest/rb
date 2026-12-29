#
# The settings dialog: the account of the roadbook (it was a tab of the
# main window), the trade types, the saved filters and the names Open
# Recent hides (all kept as name = value lines in sections of
# ~/lib/roadbook, see prefs.py).
#
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
	QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
	QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget
)

import menus
import query
from tradeform import mkindouble, nborzero
from util.upath import IGNOREDEFAULT

class AccountEdit(QWidget):
	def __init__(self, dwin):
		super(AccountEdit, self).__init__()
		self.dwin = dwin
		layout = QFormLayout(self)

		self.accbox = mkindouble("Account", 10000)
		self.accbox.editingFinished.connect(self.edited)
		self.neutbox = mkindouble("Neutral", 10)
		self.neutbox.editingFinished.connect(self.edited)
		self.fixedbox = QCheckBox("Fixed risk")
		self.fixedbox.setChecked(True)
		self.cpbox = QCheckBox("Copy Graphs")
		self.cpbox.setChecked(True)
		self.fixedbox.checkStateChanged.connect(self.edited)
		self.cpbox.checkStateChanged.connect(self.edited)

		layout.addRow(QLabel("Account"), self.accbox)
		layout.addRow(QLabel("Neutral"), self.neutbox)
		layout.addRow(QLabel("Fixed"), self.fixedbox)
		layout.addRow(QLabel("Copy Graphs"), self.cpbox)
		self.refresh()

	def edited(self):
		rb = self.dwin.rb
		if not rb or not rb.account:
			return
		a = rb.account
		acc = nborzero(self.accbox.text())
		neu = nborzero(self.neutbox.text())
		fx = self.fixedbox.isChecked()
		cp = self.cpbox.isChecked()
		if acc != a.account or neu != a.neutral or fx != a.fixed or cp  != a.copygraphs:
			neutralchanged = neu != a.neutral
			rb.account.account = acc
			rb.account.neutral = neu
			rb.account.fixed = fx
			rb.account.copygraphs = cp
			self.dwin.dirtied()
			if neutralchanged:
				# the day and group colours depend on it
				self.dwin.tradestbl.refresh()
				self.dwin.refreshcalendar()

	def refresh(self):
		rb = self.dwin.rb
		if not rb or not rb.account:
			return
		self.accbox.setText(f"{rb.account.account}")
		self.neutbox.setText(f"{rb.account.neutral}")
		self.fixedbox.setChecked(rb.account.fixed if rb else True)
		self.cpbox.setChecked(rb.account.copygraphs if rb else True)

class RecentEdit(QWidget):
	"""the patterns of the roadbook names Open Recent leaves out"""
	def __init__(self):
		super().__init__()
		lay = QVBoxLayout(self)
		lbl = QLabel("Roadbooks whose folder name matches one of these patterns, separated by commas, "
			"are left out of Open Recent and the toolbar: * is any text, ? one character, [0-9] a digit; "
			"case is ignored. Empty, none is.")
		lbl.setWordWrap(True)
		lay.addWidget(lbl)
		self.edit = QLineEdit()
		lay.addWidget(self.edit)
		row = QHBoxLayout()
		reset = QPushButton("Default Names")
		reset.setAutoDefault(False)
		reset.setToolTip("hide backups, temporary roadbooks and copies saved before a change")
		reset.clicked.connect(lambda: self.edit.setText(IGNOREDEFAULT))
		row.addWidget(reset)
		row.addStretch()
		lay.addLayout(row)
		lay.addStretch()

	def refresh(self):
		self.edit.setText(", ".join(menus.recentignore()))

	def text(self):
		return self.edit.text().strip()

class PairsEdit(QWidget):
	"""a table of name = value pairs, with buttons to add and remove rows.
	check(pairs) returns why they can't be kept, or None"""
	def __init__(self, heads, help, check=None):
		super().__init__()
		self.check = check
		lay = QVBoxLayout(self)
		lbl = QLabel(help)
		lbl.setWordWrap(True)
		lay.addWidget(lbl)
		self.table = QTableWidget(0, 2)
		self.table.setHorizontalHeaderLabels(heads)
		self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
		self.table.verticalHeader().setVisible(False)
		lay.addWidget(self.table)
		row = QHBoxLayout()
		add = QPushButton("Add")
		add.clicked.connect(self.addrow)
		rm = QPushButton("Remove")
		rm.clicked.connect(self.removerow)
		row.addWidget(add)
		row.addWidget(rm)
		row.addStretch()
		lay.addLayout(row)

	def setpairs(self, d):
		self.table.setRowCount(0)
		for k, v in d.items():
			self.addrow(k, v)

	def addrow(self, k="", v=""):
		r = self.table.rowCount()
		self.table.insertRow(r)
		self.table.setItem(r, 0, QTableWidgetItem(k if isinstance(k, str) else ""))
		self.table.setItem(r, 1, QTableWidgetItem(v))
		if not k:
			self.table.editItem(self.table.item(r, 0))

	def removerow(self):
		r = self.table.currentRow()
		if r >= 0:
			self.table.removeRow(r)

	def pairs(self):
		d = {}
		for r in range(self.table.rowCount()):
			k = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
			v = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
			if k:
				d[k] = v
		return d

def checktypes(d):
	if not d:
		return "there must be a trade type at least"
	for k, v in d.items():
		if not k.isalnum():
			return f"the letter of {v or k} must be letters or digits"
		if not v or not all(c.isalnum() or c in "-_" for c in v):
			return f"the name of {k} must be a word (it is used as a tag)"
	return None

def checkfilters(d):
	for k, v in d.items():
		if not all(c.isalnum() or c in "-_." for c in k):
			return f"the name {k!r} must be one word"
		try:
			query.Query(v, saved=d, types=query.tradetypes())
		except ValueError as e:
			return f"the filter {k}: {e}"
	return None

class SettingsDialog(QDialog):
	"""the settings; changed is emitted when the trade types or the saved
	filters change"""
	changed = Signal()

	def __init__(self, dwin):
		super().__init__(dwin)
		self.dwin = dwin
		self.setWindowTitle("RoadBook Settings")
		self.resize(560, 420)
		tabs = QTabWidget()
		self.account = AccountEdit(dwin)
		tabs.addTab(self.account, "Account")
		self.types = PairsEdit(["Letter", "Name"], "The types of trade, shown by their letter "
			"in the trades' type column. In filters, type:D or type:demo asks for one, and the "
			"name is a tag too (#demo). Trades of a type removed keep their letter.", checktypes)
		tabs.addTab(self.types, "Trade Types")
		self.filters = PairsEdit(["Name", "Filter"], "The filters saved in the filter window. "
			"Use one with @name in any filter.", checkfilters)
		tabs.addTab(self.filters, "Saved Filters")
		self.recent = RecentEdit()
		tabs.addTab(self.recent, "Open Recent")
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close)
		bb.accepted.connect(self.save)
		bb.rejected.connect(self.reject)
		lay = QVBoxLayout(self)
		lay.addWidget(tabs)
		lay.addWidget(bb)
		self.refresh()

	def refresh(self):
		self.account.refresh()
		self.recent.refresh()
		self.types.setpairs(query.tradetypes())
		self.filters.setpairs(query.savedfilters())

	def save(self):
		types, filters = self.types.pairs(), self.filters.pairs()
		for what, d, check in (("Trade Types", types, checktypes), ("Saved Filters", filters, checkfilters)):
			err = check(d)
			if err:
				QMessageBox.warning(self, what, err[0].upper() + err[1:] + ".")
				return
		self.account.edited()
		if types != query.tradetypes():
			query.savetradetypes(types)
		if filters != query.savedfilters():
			query.savefilters(filters)
		if self.recent.text() != ", ".join(menus.recentignore()):
			menus.setsetting(menus.RECENTIGNORE, self.recent.text())
		self.changed.emit()
		self.accept()
