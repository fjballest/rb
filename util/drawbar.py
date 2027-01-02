#
# the toolbar for drawing on an ImageView: the tools, color, width, undo,
# redo and delete. Shared by DayJournal and pylg's graphics window.
#
import json
import math
import time

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QGuiApplication, QIcon, QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from shiboken6 import isValid
from PySide6.QtWidgets import (
	QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLayout,
	QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QStatusBar, QToolBar, QToolButton,
	QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget
)

from util import look, phosphor
from util.drawing import (
	DRAWCOLOR, EXTENDS, FILLALPHA, TEXTSIZE, TEXTSTYLES, FIBALL, FIBROWS, FIBSETS, RECTSETS, TEXTSETS, FibShape, fmtlevels,
	fromdict, haslook, parselevels
)
from util.viewer import (
	ALIGNS, DASHNAMES, VALIGNS, ColorButton, NameBox, askreplace, combo, namekey, pickcolor, sortednames
)

COLORS = (("Red", "#e53935"), ("Green", "#2e7d32"), ("Blue", "#1e63d6"), ("Orange", "#f57c00"),
	("Purple", "#8e24aa"), ("Black", "#000000"), ("White", "#ffffff"))
WIDTHS = (1.0, 2.0, 3.0, 5.0, 8.0)
TEXTSIZES = (10, 12, 14, 16, 18, 22, 28, 36)
TOOLS = (
	("select", "Select", "S", "select, move and delete drawings; drag the image to move around. After each "
		"drawing the tool is Select again: Tab takes the last tool again, and space shows the tools at the mouse"),
	("pencil", "Pencil", "P", "draw free hand"),
	("line", "Line", "L", "draw a line: click its first point, then its second one (or drag from one to the "
		"other); double click the second one to take it across the image; shift keeps it horizontal or "
		"vertical, and the right button drops it"),
	("arrow", "Arrow", "A", "draw an arrow: click where it starts, then where it points (or drag); double "
		"click there to take it on to the edge; shift keeps it horizontal or vertical, the right button drops it"),
	("circle", "Ellipse", "C", "draw an ellipse: click its center, then any point of its edge (or drag); "
		"shift makes it a circle, and the right button drops it. Selected, drag its center or the end of "
		"a radius"),
	("rect", "Rect", "R", "draw a rectangle: click a corner, then the opposite one (or drag); double click "
		"there to take it to the right edge; the right button drops it. Double click one for its fill, "
		"middle line and label. The menu picks a kind of rectangle (BRK, FVG...)"),
	("text", "Text", "T", "write a text box; double click one to edit it"),
	("fib", "Fib", "F", "draw Fibonacci levels: from the first point (1) to the second (0), then click "
		"where the lines end, or double click on the second point to take them to the right edge; "
		"the right button drops it. The menu picks the levels"),
	("trade", "Trade", "O", "draw a trade position: click at the entry, then at the stop, then at the target; "
		"it shows as it will be while you move the mouse, and the right button drops it. On a data chart it says "
		"the prices and points of its levels"),
)

def fibsettings():
	"""where the custom levels are kept, the same for every program using
	this: ~/lib/drawing (appconf.py)"""
	from util import appconf
	return appconf.drawsettings()

MAGNETKEY = "magnet"	# the magnet is on, for every chart drawn from data

def ismagnet():
	return fibsettings().value(MAGNETKEY, False) in (True, "true", "1")

def customrows():
	"""the rows of the custom levels form, [(on, text)...], whether the
	diagonal is drawn, and whether the lines start at the second point"""
	st = fibsettings()
	try:
		d = json.loads(str(st.value("customfibrows", "")))
		rows = [(bool(on), str(t)) for on, t in d["rows"]][:FIBROWS]
		diag = bool(d.get("diagonal"))
		from2 = bool(d.get("from2"))
	except (ValueError, KeyError, TypeError):
		try:	# what was kept before the form: just the levels used
			used = set(parselevels(str(st.value("customfib", ""))))
		except ValueError:
			used = set(FIBALL)
		levels = sorted(set(FIBALL) | used)
		rows = [(l in used, f"{l:g}") for l in levels]
		diag = from2 = False
	rows += [(False, "")] * (FIBROWS - len(rows))
	return rows, diag, from2

# the sets saved by name from the custom forms, in the menus after the built-in ones
def savedfibs():
	"""{name: {"levels": [...], "diagonal": bool, "from2": bool}}, with
	"width" and "dash" too when they were set, sorted by name (namekey)"""
	try:
		d = json.loads(str(fibsettings().value("savedfibs", "") or "{}"))
		return sortednames({str(n): fibpreset(v) for n, v in d.items() if v.get("levels")})
	except (ValueError, KeyError, TypeError, AttributeError):
		return {}

def fibpreset(v):
	"""a fib set as kept: its levels, diagonal, from2, and its width, dash,
	color, label size, side, text style and label if set"""
	f = {"levels": [float(l) for l in v["levels"]], "diagonal": bool(v.get("diagonal")), "from2": bool(v.get("from2"))}
	if v.get("width") is not None:
		f["width"] = float(v["width"])
	if v.get("dash"):
		f["dash"] = str(v["dash"])
	if v.get("color"):
		f["color"] = str(v["color"])
	if v.get("size") is not None:
		f["size"] = float(v["size"])
	if v.get("labelat"):
		f["labelat"] = str(v["labelat"])
	if v.get("style"):
		f["style"] = str(v["style"])
	if v.get("label"):
		f["label"] = str(v["label"])
	return f

def fibstyle(f):
	"""the look of fib set f (STYLEKEYS), what it has of it"""
	return {k: f[k] for k in STYLEKEYS if k in f}

STYLEKEYS = FibShape.LOOK	# the look of a fib, after its levels

def fibsetof(sets, items):
	"""the name of the fib set of sets ({name: set}) that all the fibs
	items have: their levels, diagonal, from2 and label, and all the
	look it has; the one with most of it when several do, else None"""
	def has(it, f):
		st = fibstyle(f)
		return ((list(it.levels), bool(it.diagonal), bool(it.from2), it.label) ==
			(list(f["levels"]), f["diagonal"], f["from2"], f.get("label", ""))
			and all(getattr(it, k) == v for k, v in st.items()))
	names = [n for n, f in sets.items() if items and all(has(it, f) for it in items)]
	return max(names, key=lambda n: len(fibstyle(sets[n])), default=None)
LABELSIDES = (("Right", "right"), ("Left", "left"))	# where a fib's levels go

def savefib(name, levels, diagonal, from2=False, style=None):
	d = savedfibs()
	d[name] = fibpreset({"levels": list(levels), "diagonal": diagonal, "from2": from2, **(style or {})})
	setsaved("fib", d)

# what is saved of each kind of shape: its look (its text's size and
# style too), not its size or place
SHAPEKEYS = {
	"rect": ("color", "width", "fill", "alpha", "middle", "midcolor", "label", "align", "labelcolor", "dash", "size", "style"),
	"line": ("color", "width", "dash", "label", "labelcolor", "valign", "align", "size", "style", "extend", "mark"),
	"text": ("color", "size", "style", "border", "bg", "alpha"),
	"arrow": ("color", "width", "dash", "label", "labelcolor", "valign", "align", "size", "style"),
	"circle": ("color", "width", "fill", "alpha", "dash", "label", "labelcolor", "valign", "align", "size", "style"),
}
SHAPENAMES = {"rect": "Rect", "line": "Line", "arrow": "Arrow", "circle": "Ellipse", "fib": "Fib", "text": "Text"}
BUILTINLOOKS = {"rect": RECTSETS, "text": TEXTSETS}	# the built-in looks of the kinds that have them

def savedkey(kind):
	return "savedfibs" if kind == "fib" else f"saved{kind}s"

def savedshapes(kind):
	"""{name: the properties of the shape, as in RECTSETS}, sorted by name
	(namekey)"""
	try:
		d = json.loads(str(fibsettings().value(savedkey(kind), "") or "{}"))
		return sortednames({str(n): {k: v[k] for k in SHAPEKEYS[kind] if k in v} for n, v in d.items() if "color" in v})
	except (ValueError, TypeError, AttributeError):
		return {}

def saveshape(kind, name, preset):
	d = savedshapes(kind)
	d[name] = {k: preset[k] for k in SHAPEKEYS[kind] if k in preset}
	setsaved(kind, d)

def saved(kind):
	return savedfibs() if kind == "fib" else savedshapes(kind)

def setsaved(kind, d):
	"""keep d, {name: what is saved}, as the sets saved of kind, sorted by name"""
	fibsettings().setValue(savedkey(kind), json.dumps(sortednames(d)))

# the built-in sets can be edited too: what was changed of them is kept apart
def edited(kind):
	"""{built-in name: it as edited}"""
	try:
		d = json.loads(str(fibsettings().value(f"edited{kind}s", "") or "{}"))
		return {str(n): v for n, v in d.items() if isinstance(v, dict)}
	except (ValueError, TypeError):
		return {}

def setedited(kind, d):
	fibsettings().setValue(f"edited{kind}s", json.dumps(d))

def builtinsets(kind):
	"""the built-in sets of kind, {name: preset}, as edited: the fib levels
	and the looks of rectangles and text boxes; the other kinds have none"""
	if kind == "fib":
		base = {n: {"levels": list(ls), "diagonal": False, "from2": False} for n, ls in FIBSETS.items()}
	elif kind in BUILTINLOOKS:
		base = {n: dict(p) for n, p in BUILTINLOOKS[kind].items()}
	else:
		return {}
	for n, v in edited(kind).items():
		if n in base:
			try:
				base[n] = fibpreset(v) if kind == "fib" else {k: v[k] for k in SHAPEKEYS[kind] if k in v}
			except (KeyError, TypeError, ValueError):
				pass
	return base

BUILTIN = Qt.ItemDataRole.UserRole + 1	# list items of the built-in sets

class SavedDialog(QDialog):
	"""the sets in a menu: the built-in ones, to edit them (Remove puts one
	back as it came), and the ones saved, sorted by name, to edit, rename
	or remove.
	editor is called with the kind and one of them, to change it: it gives
	the new one, or None. Edit All also keeps in applied (old, new) to
	change the drawings with that look to it, those shown and those in
	the files of the window (see DrawBar.relookfn)"""
	def __init__(self, kind, taken, parent=None, editor=None):
		super().__init__(parent)
		self.kind = kind
		self.editor = editor
		self.sets = dict(saved(kind))
		self.builtins = builtinsets(kind)
		self.fixed = set(taken) - set(self.builtins)	# Plain, Custom: never a name
		self.edited = {n: v for n, v in edited(kind).items() if n in self.builtins}
		self.applied = []	# (look before, after) of Edit All: drawings with the first get the second
		self.setWindowTitle(f"{SHAPENAMES[kind]} Sets" if kind == "fib" else f"{SHAPENAMES[kind]} Looks")
		lay = QVBoxLayout(self)
		about = QLabel(f"The ones in the {SHAPENAMES[kind]} menu. Edit changes one, Edit All every drawing "
			"with it too (saved at once); double click a saved one to rename it. Remove puts a built-in one back as it came.")
		about.setWordWrap(True)	# in lines, not a wide window
		lay.addWidget(about)
		row = QHBoxLayout()
		self.list = QListWidget()
		for n in self.builtins:
			it = QListWidgetItem(f"{n} (built-in)")
			it.setData(Qt.ItemDataRole.UserRole, n)
			it.setData(BUILTIN, True)
			self.list.addItem(it)
		for n in self.sets:
			if n in self.builtins:
				continue
			it = QListWidgetItem(n)
			it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
			it.setData(Qt.ItemDataRole.UserRole, n)
			self.list.addItem(it)
		self.nbuiltin = sum(1 for n in self.builtins)
		self.list.itemChanged.connect(self.renamed)
		row.addWidget(self.list, 1)
		col = QVBoxLayout()
		for text, fn in (("Edit…", self.edit), ("Edit All…", self.editall), ("Rename", self.rename), ("Remove", self.remove)):
			if fn in (self.edit, self.editall) and editor is None:
				continue
			b = QPushButton(text)
			b.setAutoDefault(False)
			b.clicked.connect(fn)
			col.addWidget(b)
		col.addStretch()
		row.addLayout(col)
		lay.addLayout(row)
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		lay.addWidget(bb)
		if self.list.count() > self.nbuiltin:
			self.list.setCurrentRow(self.nbuiltin)	# the first saved one
		elif self.list.count():
			self.list.setCurrentRow(0)

	def names(self):
		"""the saved ones, as listed: sorted by name"""
		return [self.list.item(i).text() for i in range(self.nbuiltin, self.list.count())]

	def select(self, name):
		"""make name, built-in or saved, the current one"""
		for i in range(self.list.count()):
			if self.list.item(i).data(Qt.ItemDataRole.UserRole) == name:
				self.list.setCurrentRow(i)

	def isbuiltin(self, it):
		return it is not None and bool(it.data(BUILTIN))

	def edit(self):
		"""change the one selected, with the form of its kind: (it before,
		after), or None"""
		it = self.list.currentItem()
		if it is None or self.editor is None:
			return None
		name = it.data(Qt.ItemDataRole.UserRole)
		kept = self.edited if self.isbuiltin(it) else self.sets
		old = kept.get(name, self.builtins.get(name))
		new = self.editor(self.kind, old)
		if new is None:
			return None
		kept[name] = new
		return old, new

	def editall(self):
		"""Edit, and the drawings shown with the look it had changed to
		the new one too, once OK"""
		got = self.edit()
		if got is not None and got[0] != got[1]:
			self.applied.append(got)

	def rename(self):
		it = self.list.currentItem()
		if it is not None and not self.isbuiltin(it):
			self.list.editItem(it)

	def renamed(self, it):
		old = it.data(Qt.ItemDataRole.UserRole)
		new = " ".join(it.text().split())
		others = (set(self.sets) - {old}) | set(self.builtins)
		if not new or new == old or not askreplace(self, new, self.fixed, others):
			self.list.blockSignals(True)
			it.setText(old)
			self.list.blockSignals(False)
			return
		if new in self.builtins:	# it replaces that one, as edited
			self.edited[new] = self.sets.pop(old)
			self.list.blockSignals(True)
			self.list.takeItem(self.list.row(it))
			self.list.blockSignals(False)
			return
		for i in range(self.nbuiltin, self.list.count()):	# the saved one it replaces goes
			o = self.list.item(i)
			if o is not it and o.data(Qt.ItemDataRole.UserRole) == new:
				self.list.blockSignals(True)
				self.list.takeItem(i)
				self.list.blockSignals(False)
				break
		self.list.blockSignals(True)
		it.setText(new)
		it.setData(Qt.ItemDataRole.UserRole, new)
		self.list.takeItem(self.list.row(it))	# to its place by name
		at = [n for n in self.names() if namekey(n) < namekey(new)]
		self.list.insertItem(self.nbuiltin + len(at), it)
		self.list.setCurrentItem(it)
		self.list.blockSignals(False)
		self.sets[new] = self.sets.pop(old)

	def remove(self):
		r = self.list.currentRow()
		if r < 0:
			return
		if self.isbuiltin(self.list.item(r)):
			self.edited.pop(self.list.item(r).data(Qt.ItemDataRole.UserRole), None)	# as it came
			return
		it = self.list.takeItem(r)
		self.sets.pop(it.text(), None)

	def result_(self):
		"""what is saved, sorted by name"""
		return {n: self.sets[n] for n in self.names()}

	def edited_(self):
		"""the built-in ones changed: {name: it as edited}"""
		return dict(self.edited)

# Edit Looks: the properties it changes in many looks at once: (name,
# key, the values to pick, (text, value), or None for a color). A look
# gets those its kind has (SHAPEKEYS, STYLEKEYS for a fib)
LOOKFIELDS = (
	("Color", "color", None),
	("Line width", "width", tuple((f"{w:g} px", w) for w in WIDTHS)),
	("Line style", "dash", DASHNAMES),
	("Text size", "size", tuple((f"{z}", float(z)) for z in TEXTSIZES)),
	("Text style", "style", TEXTSTYLES),
	("Label color", "labelcolor", None),
	("Label placement", "align", ALIGNS),
	("Label above or below", "valign", VALIGNS),
	("Fib labels", "labelat", (("Right", "right"), ("Left", "left"))),
	("Extend", "extend", EXTENDS),
	("Transparency", "alpha", tuple((f"{p}%", round((100 - p) * 255 / 100)) for p in (0, 25, 50, 75, 90))),
	("Text frame", "border", (("Framed", True), ("No frame", False))),
)
LOOKKINDS = ("line", "arrow", "circle", "rect", "text", "fib")	# as in the tree of Edit Looks

def lookkeys(kind):
	"""the properties a look of kind keeps"""
	return STYLEKEYS if kind == "fib" else SHAPEKEYS[kind]

def lookmark(kind, look):
	"""what tells the drawings made with look of kind, even when the look
	changed since or they were changed by hand: its label (EQHs), a fib
	set's levels, else all of it"""
	if look.get("label"):
		return {"label": look["label"]}
	if kind == "fib":
		return {"levels": look["levels"]}
	return look

def lookname(d):
	"""the name of the look (built-in or saved, in the order of the menus)
	shape d, as saved, was made with (see lookmark), or "" if none"""
	kind = d.get("kind") if isinstance(d, dict) else None
	if kind not in LOOKKINDS:
		return ""
	it = fromdict(d)
	if it is None:
		return ""
	looks = builtinsets(kind)
	for n, v in saved(kind).items():
		looks.setdefault(n, v)
	for name, look in looks.items():
		if haslook(it, lookmark(kind, look)):
			return name
	return ""

def changedlook(kind, look, changes):
	"""look of kind with changes, {key: value}, of the properties its kind
	has; the rest as it was"""
	keys = lookkeys(kind)
	return {**look, **{k: v for k, v in changes.items() if k in keys}}

class LooksDialog(QDialog):
	"""Edit Looks: the looks picked in a tree (all, each kind, each of its
	looks, built-in and saved) get the properties checked on the right
	(LOOKFIELDS), and, asked, the drawings made with them too (see
	lookmark; all those of a kind checked whole), just those properties. applied is emitted by Apply, and by OK before
	it closes"""
	applied = Signal()

	def __init__(self, parent=None):
		super().__init__(parent)
		self.setWindowTitle("Edit Looks")
		lay = QVBoxLayout(self)
		about = QLabel("Check the looks to change on the left (a kind, or All, checks all its looks), "
			"and on the right the properties to give them, with their values. Each look gets those its kind has.")
		about.setWordWrap(True)
		lay.addWidget(about)
		row = QHBoxLayout()
		self.tree = QTreeWidget()
		self.tree.setHeaderHidden(True)
		self.top = QTreeWidgetItem(self.tree, ["All"])
		tristate = Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate
		self.top.setFlags(self.top.flags() | tristate)
		self.top.setCheckState(0, Qt.CheckState.Unchecked)
		for kind in LOOKKINDS:
			k = QTreeWidgetItem(self.top, [SHAPENAMES[kind]])
			k.setFlags(k.flags() | tristate)
			k.setCheckState(0, Qt.CheckState.Unchecked)
			for name, builtin in looknames(kind):
				it = QTreeWidgetItem(k, [f"{name} (built-in)" if builtin else name])
				it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
				it.setCheckState(0, Qt.CheckState.Unchecked)
				it.setData(0, Qt.ItemDataRole.UserRole, (kind, name, builtin))
		self.tree.expandAll()
		row.addWidget(self.tree, 1)
		grid = QGridLayout()
		self.fields = {}	# key: (its check, its widget)
		for i, (text, key, values) in enumerate(LOOKFIELDS):
			c = QCheckBox(text)
			w = ColorButton(DRAWCOLOR, text, self) if values is None else combo(values, values[0][1])
			if values is None:
				w.setAutoDefault(False)
			w.setEnabled(False)
			c.toggled.connect(w.setEnabled)
			grid.addWidget(c, i, 0)
			grid.addWidget(w, i, 1)
			self.fields[key] = (c, w)
		grid.setRowStretch(len(LOOKFIELDS), 1)
		row.addLayout(grid)
		lay.addLayout(row, 1)
		self.drawingsbox = QCheckBox("Also the drawings made with these looks, or every one of a kind checked whole (saved at once)")
		self.drawingsbox.setToolTip("the drawings made with a look (with its label, a fib with its levels, else with all of it) "
			"get the properties checked too, and so does every drawing of a kind checked whole (Line, or All): "
			"those shown (they can be undone) and those in the files")
		lay.addWidget(self.drawingsbox)
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Apply |
			QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		bb.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.applied.emit)	# and stays open
		self.applybtn = bb.button(QDialogButtonBox.StandardButton.Apply)
		lay.addWidget(bb)
		self.resize(720, 520)

	def accept(self):
		self.applied.emit()
		super().accept()

	def kinds(self):
		"""the kinds checked whole"""
		return [LOOKKINDS[i] for i in range(self.top.childCount())
			if self.top.child(i).checkState(0) == Qt.CheckState.Checked]

	def picked(self):
		"""the looks checked: [(kind, name, built-in)]"""
		got = []
		for i in range(self.top.childCount()):
			k = self.top.child(i)
			for j in range(k.childCount()):
				it = k.child(j)
				if it.checkState(0) == Qt.CheckState.Checked:
					got.append(it.data(0, Qt.ItemDataRole.UserRole))
		return got

	def changes(self):
		"""the properties checked: {key: value}"""
		got = {}
		for key, (c, w) in self.fields.items():
			if c.isChecked():
				got[key] = w.color if isinstance(w, ColorButton) else w.currentData()
		return got

	def check(self, kind=None, name=None):
		"""check a look (kind and name), all of a kind, or all: for the tests"""
		for i in range(self.top.childCount()):
			k = self.top.child(i)
			for j in range(k.childCount()):
				it = k.child(j)
				t = it.data(0, Qt.ItemDataRole.UserRole)
				if (kind is None or t[0] == kind) and (name is None or t[1] == name):
					it.setCheckState(0, Qt.CheckState.Checked)

def looknames(kind):
	"""the looks of kind in its menu: [(name, built-in)], built-in first"""
	builtins = builtinsets(kind)
	return [(n, True) for n in builtins] + [(n, False) for n in saved(kind) if n not in builtins]

def rowlevels(rows):
	"""the levels of the rows that are on, sorted; ValueError if one is not
	a number or there are none"""
	return parselevels(" ".join(t for on, t in rows if on and t.strip()))

class FibDialog(QDialog):
	"""the custom fib levels: FIBROWS levels in two columns, each one with a
	check to use it, whether to draw the diagonal, whether the lines
	start at the second point (From 2) and, for a fib drawn, whether they
	go on to the right edge (extend); changed is emitted on every change,
	to show it"""
	changed = Signal()

	def __init__(self, rows, diagonal, parent=None, taken=(), from2=False, style=None, extend=None):
		super().__init__(parent)
		self.fixed = {"Custom"}	# a name that can't be used
		self.existing = set(taken) - self.fixed	# the names in the menu: replaced if the user says so
		self.setWindowTitle("Custom Fib Levels")
		lay = QVBoxLayout(self)
		lay.addWidget(QLabel("The levels checked are drawn: 0 is at the second point, 1 at the first."))
		grid = QGridLayout()
		half = (len(rows) + 1) // 2
		self.checks, self.edits = [], []
		for i, (on, text) in enumerate(rows):
			c = QCheckBox()
			c.setChecked(on)
			e = QLineEdit(text)
			e.setPlaceholderText("level")
			e.setMaximumWidth(90)
			e.textEdited.connect(lambda t, c=c: c.setChecked(bool(t.strip())))
			col = 0 if i < half else 3
			grid.addWidget(c, i % half, col)
			grid.addWidget(e, i % half, col + 1)
			self.checks.append(c)
			self.edits.append(e)
		grid.setColumnMinimumWidth(2, 24)
		grid.setColumnStretch(5, 1)	# the room left goes after the levels
		lay.addLayout(grid)
		self.diagbox = QCheckBox("Draw the diagonal")
		self.diagbox.setToolTip("the dashed line from the first point to the second")
		self.diagbox.setChecked(diagonal)
		self.from2box = QCheckBox("From 2")
		self.from2box.setToolTip("the lines start at the second point, not at the first, and go to the third")
		self.from2box.setChecked(from2)
		row = QHBoxLayout()
		row.addWidget(self.diagbox)
		row.addWidget(self.from2box)
		self.extendbox = None
		if extend is not None:
			self.extendbox = QCheckBox("Extend right")
			self.extendbox.setToolTip("the lines go on to the right edge of the chart")
			self.extendbox.setChecked(bool(extend))
			self.extendbox.toggled.connect(lambda *_: self.changed.emit())
			row.addWidget(self.extendbox)
		row.addStretch()
		clear = QPushButton("Clear")
		clear.setToolTip("uncheck all the levels")
		clear.setAutoDefault(False)
		clear.clicked.connect(self.clear)
		row.addWidget(clear)
		lay.addLayout(row)
		self.width = self.dash = self.color = None
		self.size = self.labelat = None
		self.textstyle = self.label = None
		if style is not None:	# (width, dash, color, size, labelat, style, label) of a fib drawn: STYLEKEYS
			from util.viewer import DASHNAMES, SIZES, TEXTSTYLES, WIDTHS, ColorButton, combo
			row = QHBoxLayout()
			row.addWidget(QLabel("Width:"))
			self.width = combo([(f"{w:g} px", w) for w in WIDTHS], style[0])
			row.addWidget(self.width)
			row.addWidget(QLabel("Style:"))
			self.dash = combo(DASHNAMES, style[1])
			row.addWidget(self.dash)
			row.addWidget(QLabel("Color:"))
			self.color = ColorButton(style[2], "Fib color", self)
			self.color.setAutoDefault(False)
			row.addWidget(self.color)
			row.addStretch()
			lay.addLayout(row)
			row = QHBoxLayout()
			row.addWidget(QLabel("Labels:"))
			self.labelat = combo(LABELSIDES, style[4])
			self.labelat.setToolTip("where the levels go: past the right end of the lines, or before their left end")
			row.addWidget(self.labelat)
			row.addWidget(QLabel("Size:"))
			self.size = combo([(f"{s:g}", float(s)) for s in SIZES], float(style[3]))
			self.size.setToolTip("the size of the levels' text")
			row.addWidget(self.size)
			self.textstyle = combo(TEXTSTYLES, style[5])
			self.textstyle.setToolTip("the levels' text: normal, bold, slant or both")
			row.addWidget(self.textstyle)
			row.addWidget(QLabel("Text:"))
			self.label = QLineEdit(style[6])
			self.label.setPlaceholderText("label")
			self.label.setToolTip("a label shown with each level: after it at the right, before it at the left")
			self.label.textChanged.connect(lambda *_: self.changed.emit())
			row.addWidget(self.label, 1)
			lay.addLayout(row)
		row = QHBoxLayout()
		self.namerow = QWidget()	# the name and its label
		self.namerow.setLayout(row)
		row.setContentsMargins(0, 0, 0, 0)
		row.addWidget(QLabel("Name:"))
		self.namebox = NameBox(self.existing)
		self.namebox.setPlaceholderText("to keep these levels in the Fib menu")
		self.namebox.setToolTip("a short name, like OTE2; the levels are saved under it and show up "
			"in the menu. Pick one in the list to replace it")
		row.addWidget(self.namebox, 1)
		lay.addWidget(self.namerow)
		bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
		bb.accepted.connect(self.accept)
		bb.rejected.connect(self.reject)
		lay.addWidget(bb)
		for c, e in zip(self.checks, self.edits):
			c.toggled.connect(lambda *_: self.changed.emit())
			e.textChanged.connect(lambda *_: self.changed.emit())
		self.diagbox.toggled.connect(lambda *_: self.changed.emit())
		self.from2box.toggled.connect(lambda *_: self.changed.emit())
		for c in (self.width, self.dash, self.size, self.labelat, self.textstyle):
			if c is not None:
				c.currentIndexChanged.connect(lambda *_: self.changed.emit())
		if self.color is not None:
			self.color.picked.connect(lambda *_: self.changed.emit())

	def shown(self):
		"""the levels, diagonal and from2 as they are now, or None if they
		are not levels yet"""
		try:
			return rowlevels(self.rows()), self.diagonal(), self.from2()
		except ValueError:
			return None

	def from2(self):
		return self.from2box.isChecked()

	def style(self):
		"""the look picked (STYLEKEYS), when it asks for it"""
		if self.width is None:
			return ()
		return (self.width.currentData(), self.dash.currentData(), self.color.color, self.size.currentData(),
			self.labelat.currentData(), self.textstyle.currentData(), self.label.text().strip())

	def extended(self):
		"""(whether the lines go to the right edge,) when it asks for it"""
		return () if self.extendbox is None else (self.extendbox.isChecked(),)

	def rows(self):
		return [(c.isChecked(), e.text().strip()) for c, e in zip(self.checks, self.edits)]

	def diagonal(self):
		return self.diagbox.isChecked()

	def clear(self):
		for c in self.checks:
			c.setChecked(False)

	def name(self):
		return " ".join(self.namebox.text().split())

	def accept(self):
		bad = [t for on, t in self.rows() if on and t]
		bad = [t for t in bad if not isnumber(t)]
		if bad:
			QMessageBox.warning(self, "Fib levels", f"Not a number: {', '.join(bad)}")
			return
		try:
			rowlevels(self.rows())
		except ValueError:
			QMessageBox.warning(self, "Fib levels", "Check at least one level.")
			return
		if self.name() and not askreplace(self, self.name(), self.fixed, self.existing):
			return
		super().accept()

def isnumber(t):
	try:
		float(t)
		return True
	except ValueError:
		return False

class FloatBar(QWidget):
	"""the window for the drawing bar when it is detached: it stays on top,
	and closing it puts the bar back"""
	def __init__(self, bar, parent):
		super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
		self.bar = bar
		self.setWindowTitle("Draw")
		self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
		lay = QVBoxLayout(self)
		lay.setContentsMargins(2, 2, 2, 2)
		lay.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)	# as wide as all the buttons

	def closeEvent(self, ev):
		ev.ignore()
		self.bar.attach()

class QuickBar(QWidget):
	"""the tools of the drawing bar, with their menus, at the mouse, for a
	moment (the space bar on the image): it goes once one is picked, a
	look from a menu too (the wheel shows them, as on the bar), Esc or
	space, or with a click elsewhere, that closes its menu too, if one is
	open, and does nothing else"""
	def __init__(self, bar, at):
		super().__init__(bar.window(), Qt.WindowType.Popup)
		self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)	# the click that closes it goes nowhere
		self.bar = bar
		lay = QHBoxLayout(self)
		lay.setContentsMargins(2, 2, 2, 2)
		lay.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
		tb = self.tools = QToolBar(self)
		tb.setIconSize(bar.iconSize())
		tb.setToolButtonStyle(bar.toolButtonStyle())
		self.menus = []
		a = bar.frontfn(self) if bar.frontfn is not None else None
		bar.frontact = a
		if a is not None:
			tb.addAction(a)
			b = tb.widgetForAction(a)
			b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
			b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
			b.installEventFilter(bar)	# the wheel turns its choices
			a.menu().triggered.connect(self.picked)
			a.menu().installEventFilter(self)
			self.menus.append(a.menu())
			tb.addSeparator()
		for tool, *_ in TOOLS:
			a = bar.toolacts[tool]
			tb.addAction(a)
			b, home = tb.widgetForAction(a), bar.widgetForAction(a)
			st = home.toolButtonStyle() if home is not None else Qt.ToolButtonStyle.ToolButtonIconOnly
			if st == Qt.ToolButtonStyle.ToolButtonTextOnly and not a.icon().isNull():
				st = Qt.ToolButtonStyle.ToolButtonIconOnly	# its icon, as the bar's
			b.setToolButtonStyle(st)	# as the bar's buttons
			b.installEventFilter(bar)	# the wheel shows its looks, as on the bar
			if a.menu() is not None:
				b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
				a.menu().triggered.connect(self.picked)
				a.menu().installEventFilter(self)
				self.menus.append(a.menu())
		b = bar.backfn(self) if bar.backfn is not None else None
		if b is not None:
			tb.addSeparator()
			tb.addWidget(b)
			if b.menu() is not None:
				b.menu().triggered.connect(self.picked)
				b.menu().installEventFilter(self)
				self.menus.append(b.menu())
		lay.addWidget(tb)
		bar.view.toolchanged.connect(self.picked)
		self.adjustSize()
		r = QGuiApplication.screenAt(at).availableGeometry() if QGuiApplication.screenAt(at) else None
		p = at - QPoint(self.width() // 2, self.height() // 2)
		if r is not None:
			p.setX(max(r.left(), min(p.x(), r.right() - self.width())))
			p.setY(max(r.top(), min(p.y(), r.bottom() - self.height())))
		self.move(p)

	def picked(self, *_):
		"""a tool or a look picked: they go, and its view's window is the
		active one, the view with the focus (space may show them over a
		window that wasn't active, see viewer.keyatmouse); once the menu
		it was picked from is gone: closed, or another window made active,
		while a menu is still closing, macOS leaves it stuck open, and the
		app takes it for a popup up: the mouse went to it, not the chart"""
		QTimer.singleShot(0, self.done)

	def done(self):
		if not isValid(self):
			return
		self.close()
		v = self.bar.view
		if isValid(v):
			if not v.window().isActiveWindow():
				v.window().activateWindow()
			v.setFocus(Qt.FocusReason.OtherFocusReason)

	def eventFilter(self, obj, ev):
		"""a click out of one of its menus and of it closes both"""
		if ev.type() == QEvent.Type.MouseButtonPress and obj in self.menus:
			p = ev.globalPosition().toPoint()
			if not obj.geometry().contains(p) and not self.geometry().contains(p):
				obj.close()
				self.close()
				return True
		return False

	def closeEvent(self, ev):
		for m in self.menus:
			m.removeEventFilter(self)
			try:
				m.triggered.disconnect(self.picked)
			except (RuntimeError, TypeError):
				pass
		try:
			self.bar.view.toolchanged.disconnect(self.picked)
		except (RuntimeError, TypeError):
			pass
		if self.bar.quickbar is self:
			self.bar.quickbar = None
			self.bar.frontact = None
		super().closeEvent(ev)

	def keyPressEvent(self, ev):
		if ev.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space):
			self.close()
			return
		v = self.bar.view
		if v.takestyped(ev):	# a time frame typed, say: it goes, the image takes the keys
			self.close()
			v.setFocus()
			v.typekey(ev)
			return
		super().keyPressEvent(ev)

WHEELSTEP = 120	# angleDelta of a notch of a wheel: one look
STILL = 2	# pixels a mouse may wander and still stand where it was
QUIET = 0.3	# seconds after the wheel turns that the mouse's moves are let go

class WheelPick(QObject):
	"""the wheel on a tool's button: the looks of its menu (fib sets,
	rectangles, lines saved...) pop up in a list centered on the button,
	with the one in use on it, lit. The wheel turns the looks through
	that row, as a drum, round and round: the list stays where it is
	(macOS stops sending a Magic Mouse's scroll when the window under the
	mouse moves) and the mouse too (moving it would need the macOS
	Accessibility permission). A click or Enter picks the one lit; space,
	or the mouse leaving it, closes it, back to the tools at the mouse if
	it came from them. It takes the wheel events while shown (an app
	filter): the rest of a scroll of a Magic Mouse or trackpad goes to
	the button where it started, not to the list. The moves of a mouse
	standing still, that macOS sends, and those while the wheel turns (a
	Magic Mouse drifts) are let go, not to light the row under it"""
	def __init__(self, bar, source, button):
		self.menu = QMenu(bar)
		super().__init__(self.menu)
		self.bar = bar
		self.button = button
		self.turned = 0.0	# the looks the wheel turned, short of one
		self.acts = [x for x in source.actions() if x.isCheckable() and x.isEnabled() and x.isVisible()]
		self.at = self.acts.index(self.current())	# the row lit, on the button
		self.first = 0	# the look in the first row
		self.rows = []
		for i in range(len(self.acts)):
			r = self.menu.addAction("")
			r.setCheckable(True)
			r.triggered.connect(lambda _=False, i=i: self.look(i).trigger())
			self.rows.append(r)
		self.show()
		self.still = QCursor.pos()	# where the mouse stands, until it moves
		self.wheeled = time.monotonic()	# when the wheel last turned
		m = self.menu
		m.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		m.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)	# the click that closes it goes nowhere
		m.installEventFilter(self)
		QApplication.instance().installEventFilter(self)
		m.aboutToHide.connect(self.done)
		bar.wheelpick = self
		m.adjustSize()
		# macOS sends a Magic Mouse's scroll to the window under the mouse
		# it began on, and stops when another one takes the mouse: this
		# one doesn't; Qt still gives it the mouse, as the popup
		m.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
		c = button.mapToGlobal(button.rect().center())
		m.popup(QPoint(c.x() - m.width() // 2, c.y() - m.actionGeometry(self.rows[self.at]).center().y()))
		# popup keeps it on the screen: by a bar at its top it may be
		# lower. Never moved after (that stops the scroll): the row that
		# came on the button, or the nearest, is the one lit
		ys = [m.mapToGlobal(m.actionGeometry(r).center()).y() for r in self.rows]
		near = min(range(len(ys)), key=lambda i: abs(ys[i] - c.y()))
		self.first = (self.at - near) % len(self.acts)
		self.at = near
		self.show()
		m.setActiveAction(self.rows[self.at])

	def current(self):
		return next((x for x in self.acts if x.isChecked()), self.acts[0])

	def look(self, i):
		"""the look in row i"""
		return self.acts[(self.first + i) % len(self.acts)]

	def lit(self):
		"""the look lit"""
		r = self.menu.activeAction()
		return self.look(self.rows.index(r)) if r in self.rows else None

	def show(self):
		"""the looks in the rows, as the drum is turned"""
		for i, r in enumerate(self.rows):
			x = self.look(i)
			r.setText(x.text())
			r.setIcon(x.icon())
			r.setChecked(x.isChecked())

	def done(self):
		if self.bar.wheelpick is self:
			self.bar.wheelpick = None
		QApplication.instance().removeEventFilter(self)

	def looksturned(self, ev):
		"""the looks wheel event ev turns, a fraction maybe: a notch of a
		wheel is one, and on a Magic Mouse or trackpad (pixels) a row of
		the list is one, so it follows the finger"""
		px = ev.pixelDelta().y()
		if px:
			return px / max(1, self.menu.actionGeometry(self.rows[0]).height())
		return ev.angleDelta().y() / WHEELSTEP

	def step(self, n):
		"""turn the drum n looks on (back when n < 0), lighting the row on
		the button again"""
		self.first = (self.first + n) % len(self.acts)
		self.show()
		self.menu.setActiveAction(self.rows[self.at])
		self.still = QCursor.pos()

	def eventFilter(self, obj, ev):
		if ev.type() == QEvent.Type.Wheel:	# wherever it goes
			self.wheeled = time.monotonic()
			if ev.phase() == Qt.ScrollPhase.ScrollEnd:
				return False	# on, for Qt to let go of the button the scroll began on
			if ev.phase() == Qt.ScrollPhase.ScrollMomentum:
				return True	# the coasting after the finger leaves: it follows the finger only
			self.turned += self.looksturned(ev)
			n = max(-1, min(1, int(self.turned)))	# one look at most: a fast swipe skips none
			if n:
				self.turned = 0.0
				self.step(-n)	# turned down, the next one
			return True
		if obj is not self.menu:
			return False
		if ev.type() == QEvent.Type.MouseMove:
			p = ev.globalPosition().toPoint()
			if self.still is not None and (p - self.still).manhattanLength() <= STILL:
				return True	# not moved: the one lit stays
			if time.monotonic() - self.wheeled < QUIET:
				return True	# drifting while the wheel turns
			self.still = None
			if not self.menu.geometry().contains(p):
				self.menu.close()	# left: another one can be called elsewhere
				return True
			return False
		mouse = ev.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
		if mouse and not self.menu.rect().contains(ev.position().toPoint()):
			q = self.bar.quickbar
			if q is not None and q.geometry().contains(ev.globalPosition().toPoint()):
				return False	# on the tools at the mouse: as a menu of theirs
			self.menu.close()	# elsewhere: it goes, and the tools at the mouse too
			if q is not None:
				q.close()
			return True
		if ev.type() == QEvent.Type.MouseButtonPress:
			return True	# the press would light the row under the mouse
		if ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Space:
			self.menu.close()	# back to the tools at the mouse, if it came from them
			return True
		if mouse:	# the one lit, not the one under the mouse
			x = self.lit()
			self.menu.close()
			if x is not None:
				x.trigger()
			return True
		return False

def rectswatch(d):
	"""an icon for the rectangle preset d: its fill and border"""
	pm = QPixmap(16, 12)
	pm.fill(swatchfill(d) if d.get("fill") else QColor("#ffffff"))
	p = QPainter(pm)
	p.setPen(QColor(d["color"]))
	p.drawRect(0, 0, 15, 11)
	p.setPen(QColor(d.get("midcolor") or d["color"]))
	p.drawLine(2, 6, 13, 6)
	p.end()
	return QIcon(pm)

def textswatch(d):
	"""an icon for a text look: an A in its color and style, on its
	background, in its frame"""
	pm = QPixmap(16, 12)
	pm.fill(QColor(d["bg"]) if d.get("bg") else Qt.GlobalColor.transparent)
	p = QPainter(pm)
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	c = QColor(d.get("color", "#000000"))
	if d.get("border"):
		p.setPen(QPen(c, 1))
		p.drawRect(0, 0, 15, 11)
	f = p.font()
	f.setPixelSize(10)
	f.setBold("bold" in d.get("style", ""))
	f.setItalic("slant" in d.get("style", ""))
	p.setFont(f)
	p.setPen(c)
	p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "A")
	p.end()
	return QIcon(pm)

def lookswatch(d, kind):
	"""an icon for a look of kind"""
	if kind == "rect":
		return rectswatch(d)
	if kind == "text":
		return textswatch(d)
	return lineswatch(d, kind)

def swatchfill(d):
	"""the fill of look d in its icon: seen however transparent it is"""
	c = QColor(d["fill"])
	c.setAlpha(max(d.get("alpha", FILLALPHA), 90))
	return c

def lineswatch(d, kind):
	"""an icon for a saved line, arrow or circle: its color and style"""
	pm = QPixmap(16, 12)
	pm.fill(Qt.GlobalColor.transparent)
	p = QPainter(pm)
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	pen = QPen(QColor(d.get("color", "#000000")), min(3.0, float(d.get("width", 2))))
	pen.setStyle({"dash": Qt.PenStyle.DashLine, "dot": Qt.PenStyle.DotLine}.get(d.get("dash"), Qt.PenStyle.SolidLine))
	p.setPen(pen)
	if kind == "circle":
		if d.get("fill"):
			p.setBrush(swatchfill(d))
		p.drawEllipse(2, 1, 12, 10)
	else:
		p.drawLine(1, 10, 14, 2)
	p.end()
	return QIcon(pm)

def svgicon(svg):
	"""svg drawn as an icon, at a few sizes"""
	r = QSvgRenderer(QByteArray(svg.encode()))
	ic = QIcon()
	for size in (16, 18, 24, 32, 36, 48):
		pm = QPixmap(size, size)
		pm.fill(Qt.GlobalColor.transparent)
		p = QPainter(pm)
		p.setRenderHint(QPainter.RenderHint.Antialiasing)
		r.render(p, QRectF(1, 1, size - 2, size - 2))	# Phosphor's fill the box
		p.end()
		ic.addPixmap(pm)
	return ic

def glyph(kind, color):
	"""a drawn icon: "undo" and "redo" (a curved arrow), "delete" (a bin), "zoomin",
	"zoomout", "realsize" and "fit" (a magnifier), "copy", "eye", "eyeoff", "gear", "camera", "page" and "strip" (paging or continuous data charts), the drawing tools ("select", "pencil", "line", "arrow",
	"circle", "rect", "text", "fib", "trade") and "detach"; also those of the apps'
	buttons util/phosphor.py has ("clear", "ind", "new", "del", "edit", "find",
	"graphics", "stats", "filter", "prev", "next", "more", "osview", "dup",
	"journal", "import", "captures", "data", "magnet"). Those util/phosphor.py has
	are its icons; the rest ("page", "strip", "trade") are drawn here."""
	svg = phosphor.svg(kind, QColor(color).name())
	if svg is not None:
		return svgicon(svg)
	pm = QPixmap(36, 36)
	pm.setDevicePixelRatio(2)
	pm.fill(Qt.GlobalColor.transparent)
	p = QPainter(pm)
	p.setRenderHint(QPainter.RenderHint.Antialiasing)
	pen = QPen(color, 1.6)
	pen.setCapStyle(Qt.PenCapStyle.RoundCap)
	pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
	p.setPen(pen)
	if kind in ("undo", "redo"):
		if kind == "redo":
			p.translate(18, 0)
			p.scale(-1, 1)
		path = QPainterPath()
		path.moveTo(4.5, 7)
		path.lineTo(11, 7)
		path.cubicTo(15.5, 7, 15.5, 14.5, 11, 14.5)
		path.lineTo(7, 14.5)
		p.drawPath(path)
		p.drawLine(QPointF(4.5, 7), QPointF(7.5, 4))
		p.drawLine(QPointF(4.5, 7), QPointF(7.5, 10))
	elif kind in ("zoomin", "zoomout", "realsize", "fit"):	# a magnifier, with +, -, = or a double arrow
		p.drawEllipse(QPointF(7.5, 7.5), 5, 5)
		p.drawLine(QPointF(11.2, 11.2), QPointF(15.5, 15.5))
		if kind in ("zoomin", "zoomout"):
			p.drawLine(QPointF(5.2, 7.5), QPointF(9.8, 7.5))
		if kind == "zoomin":
			p.drawLine(QPointF(7.5, 5.2), QPointF(7.5, 9.8))
		if kind == "realsize":
			p.drawLine(QPointF(5.3, 6.4), QPointF(9.7, 6.4))
			p.drawLine(QPointF(5.3, 8.6), QPointF(9.7, 8.6))
		if kind == "fit":
			p.drawLine(QPointF(5, 7.5), QPointF(10, 7.5))
			for x, d in ((5, 1), (10, -1)):
				p.drawLine(QPointF(x, 7.5), QPointF(x + 1.6*d, 6))
				p.drawLine(QPointF(x, 7.5), QPointF(x + 1.6*d, 9))
	elif kind == "page":	# a sheet with its corner folded and lines of text
		path = QPainterPath()
		path.moveTo(4.5, 2.5)
		path.lineTo(10.5, 2.5)
		path.lineTo(14, 6)
		path.lineTo(14, 15.5)
		path.lineTo(4.5, 15.5)
		path.closeSubpath()
		p.drawPath(path)
		p.drawLine(QPointF(10.5, 2.5), QPointF(10.5, 6))
		p.drawLine(QPointF(10.5, 6), QPointF(14, 6))
		for y in (9, 11.5, 14):
			p.drawLine(QPointF(6.5, y - 0.5), QPointF(12, y - 0.5))
	elif kind == "strip":	# a strip running on past both sides, with arrows
		p.drawLine(QPointF(1.5, 5), QPointF(16.5, 5))
		p.drawLine(QPointF(1.5, 13), QPointF(16.5, 13))
		for x in (6, 12):
			p.drawLine(QPointF(x, 5), QPointF(x, 13))
		for x, d in ((2.5, 1), (15.5, -1)):
			p.drawLine(QPointF(x, 9), QPointF(x + 2 * d, 7.5))
			p.drawLine(QPointF(x, 9), QPointF(x + 2 * d, 10.5))
	elif kind == "copy":	# two sheets
		p.drawRoundedRect(QRectF(6.5, 6, 8, 10), 1.2, 1.2)
		path = QPainterPath()
		path.moveTo(4, 12.5)
		path.lineTo(3.5, 12.5)
		path.lineTo(3.5, 2.5)
		path.lineTo(11, 2.5)
		path.lineTo(11, 4)
		p.drawPath(path)
	elif kind in ("eye", "eyeoff"):	# the drawings shown, or hidden (struck out)
		path = QPainterPath()
		path.moveTo(2, 9)
		path.quadTo(9, 1.5, 16, 9)
		path.quadTo(9, 16.5, 2, 9)
		p.drawPath(path)
		p.drawEllipse(QPointF(9, 9), 2.4, 2.4)
		if kind == "eyeoff":
			p.drawLine(QPointF(3.5, 15.5), QPointF(14.5, 2.5))
	elif kind == "camera":	# a body with its lens and its top bump
		p.drawRoundedRect(QRectF(2.5, 5.5, 13, 9.5), 2, 2)
		p.drawLine(QPointF(6.5, 5.5), QPointF(7.8, 3.5))
		p.drawLine(QPointF(7.8, 3.5), QPointF(10.2, 3.5))
		p.drawLine(QPointF(10.2, 3.5), QPointF(11.5, 5.5))
		p.drawEllipse(QPointF(9, 10.2), 2.8, 2.8)
	elif kind == "gear":
		path = QPainterPath()
		for i in range(16):	# 8 teeth
			a = i * math.pi / 8
			r = 7 if i % 2 == 0 else 5.2
			for da in (-0.17, 0.17):
				pt = QPointF(9 + r * math.cos(a + da), 9 + r * math.sin(a + da))
				if path.elementCount() == 0:
					path.moveTo(pt)
				else:
					path.lineTo(pt)
		path.closeSubpath()
		p.drawPath(path)
		p.drawEllipse(QPointF(9, 9), 2.2, 2.2)
	elif kind == "select":	# the mouse pointer
		path = QPainterPath()
		for i, (x, y) in enumerate(((5, 2.5), (5, 14.5), (8, 11.5), (10.2, 16), (12.2, 15), (10, 10.6), (14, 10.6))):
			path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
		path.closeSubpath()
		p.drawPath(path)
	elif kind == "pencil":	# slanted, with its tip at the bottom left
		p.translate(9, 9)
		p.rotate(-45)
		p.drawRect(QRectF(-3.5, -2.2, 9.5, 4.4))
		p.drawLine(QPointF(3.6, -2.2), QPointF(3.6, 2.2))
		path = QPainterPath()
		path.moveTo(-3.5, -2.2)
		path.lineTo(-7.5, 0)
		path.lineTo(-3.5, 2.2)
		p.drawPath(path)
	elif kind == "line":	# with its two ends
		p.drawLine(QPointF(4, 14), QPointF(14, 4))
		p.setBrush(color)
		for x, y in ((4, 14), (14, 4)):
			p.drawEllipse(QPointF(x, y), 1.4, 1.4)
	elif kind == "arrow":
		p.drawLine(QPointF(4, 14), QPointF(14, 4))
		p.drawLine(QPointF(14, 4), QPointF(8.5, 4.5))
		p.drawLine(QPointF(14, 4), QPointF(13.5, 9.5))
	elif kind == "circle":
		p.drawEllipse(QPointF(9, 9), 6.5, 5.5)
	elif kind == "rect":
		p.drawRect(QRectF(3, 4.5, 12, 9))
	elif kind == "text":	# a T
		pen.setWidthF(2)
		pen.setCapStyle(Qt.PenCapStyle.FlatCap)
		p.setPen(pen)
		p.drawLine(QPointF(4, 4), QPointF(14, 4))
		p.drawLine(QPointF(9, 4), QPointF(9, 15))
	elif kind == "fib":	# levels, from a swing
		for y in (3.5, 7.7, 10.3, 14.5):
			p.drawLine(QPointF(7, y), QPointF(16, y))
		thin = QPen(pen)
		thin.setWidthF(1.1)
		p.setPen(thin)
		p.drawLine(QPointF(2.5, 14.5), QPointF(5.5, 3.5))
	elif kind == "trade":	# a position: the target zone over the stop zone
		g = QColor(8, 153, 129)
		r = QColor(242, 54, 69)
		p.fillRect(QRectF(3, 3, 12, 6), g)
		p.fillRect(QRectF(3, 9, 12, 5), r)
		p.drawLine(QPointF(3, 9), QPointF(15, 9))
	elif kind == "detach":	# a window out of another
		p.drawRect(QRectF(2.5, 6.5, 9, 9))
		p.drawLine(QPointF(7.5, 10.5), QPointF(15, 3))
		p.drawLine(QPointF(15, 3), QPointF(10.5, 3))
		p.drawLine(QPointF(15, 3), QPointF(15, 7.5))
	else:
		p.drawLine(QPointF(3.5, 5), QPointF(14.5, 5))
		p.drawLine(QPointF(7, 5), QPointF(7.5, 3))
		p.drawLine(QPointF(7.5, 3), QPointF(10.5, 3))
		p.drawLine(QPointF(10.5, 3), QPointF(11, 5))
		path = QPainterPath()
		path.moveTo(5, 5)
		path.lineTo(6, 15)
		path.lineTo(12, 15)
		path.lineTo(13, 5)
		p.drawPath(path)
		for x in (7.7, 9, 10.3):
			p.drawLine(QPointF(x, 7.5), QPointF(x, 12.5))
	p.end()
	return QIcon(pm)

# the line styles: how they look, their names and how drawings keep them
DASHES = (("━━", "Solid", "solid"), ("╍╍", "Dashed", "dash"), ("┈┈", "Dotted", "dot"))

STYLES = {"both": Qt.ToolButtonStyle.ToolButtonTextBesideIcon, "icons": Qt.ToolButtonStyle.ToolButtonIconOnly,
	"text": Qt.ToolButtonStyle.ToolButtonTextOnly}

def applystyle(tb, style, compact=()):
	"""set the buttons of toolbar tb to style ("both", "icons" or "text"):
	those without an icon show their text whatever the style, and those of
	the actions in compact only their icon unless it is "text" """
	for a in tb.actions():
		w = tb.widgetForAction(a)
		if not isinstance(w, QToolButton) or w.defaultAction() is None:
			continue	# a button of its own, like the color, keeps its look
		a = w.defaultAction()	# Open's, with its menu, is another action's
		if a.icon().isNull():
			w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
		elif not a.iconText():	# an icon and no text, like the color
			w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
		elif style != "text" and a in compact:
			w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
		else:
			w.setToolButtonStyle(STYLES.get(style, STYLES["both"]))

def colorswatch(c):
	pm = QPixmap(14, 14)
	pm.fill(QColor(c))
	return QIcon(pm)

class DrawBar(QToolBar):
	def __init__(self, view, parent=None):
		super().__init__("Draw", parent)
		self.view = view
		look.toolbar(self)
		self.setIconSize(QSize(18, 18))
		self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
		self.floating = None	# the FloatBar while it is detached
		self.home = None		# where it goes back: the QMainWindow or the layout, and where in it
		self.viewsfn = None		# the window's: () -> the views whose drawings Edit All changes (else the bar's)
		self.relookfn = None	# and (kind, old, new): Edit All on the drawings kept in files too (see relookfiles)
		self.looksact = QAction("Edit Looks…", self)	# for the window's Edit menu
		self.looksact.setToolTip("give many looks at once a text size, line width, label placement, text style... "
			"and, if asked, the drawings with them too")
		self.looksact.triggered.connect(self.editlooks)
		self.detachact = QAction(glyph("detach", self.palette().color(QPalette.ColorRole.ButtonText)), "Detach", self)
		self.detachact.setCheckable(True)
		self.detachact.setToolTip("detach the drawing tools as a floating bar that stays on top; "
			"click again, or close it, to put it back")
		self.detachact.toggled.connect(lambda on: self.detach() if on else self.attach())
		self.addAction(self.detachact)
		group = QActionGroup(self)
		group.setExclusive(True)
		self.toolacts = {}
		for tool, text, key, tip in TOOLS:
			a = QAction(glyph(tool, self.palette().color(QPalette.ColorRole.ButtonText)), text, self)
			a.setCheckable(True)
			a.setToolTip(f"{tip} ({key} on the image)")
			a.triggered.connect(lambda _=False, t=tool: self.view.settool(t))
			group.addAction(a)
			self.addAction(a)
			self.toolacts[tool] = a
			self.widgetForAction(a).installEventFilter(self)	# the wheel shows its looks
		self.scrollstarts = False	# a scroll began on a tool and opened nothing yet
		self.wheelpick = None	# the looks the wheel shows, while shown
		self.toolacts["select"].setChecked(True)
		self.magnetact = QAction(glyph("magnet", self.palette().color(QPalette.ColorRole.ButtonText)), "Magnet", self)
		self.magnetact.setCheckable(True)
		self.magnetact.setToolTip("the magnet: the points of new drawings, and those dragged, go to the open, "
			"high, low or close of the candle nearest (M on the chart). Only on charts drawn from data")
		self.magnetact.toggled.connect(self.setmagnet)
		self.addAction(self.magnetact)
		view.magnetchanged.connect(self.magnetchanged)
		view.snapchanged.connect(self.magnetact.setVisible)
		self.magnetact.setVisible(view.snapfn is not None)
		view.setmagnet(ismagnet())
		self.shapeacts, self.shapenames = {}, {}
		self.mkfibmenu()
		for kind in ("rect", "line", "arrow", "circle", "text"):
			self.mkshapemenu(kind)
		view.shapesaved.connect(self.shapesaved)
		view.toolchanged.connect(self.toolchanged)
		self.quickbar = None	# the tools at the mouse, while shown (see quick)
		# set by the app: frontfn(parent) gives an action with a menu of
		# checkable choices put first in the tools at the mouse (DayJournal:
		# the time frame of the chart), or None; the wheel turns them as it
		# does the looks of a tool
		self.frontfn = None
		self.frontact = None	# the one shown now
		# and backfn(parent) a button put last in them, or None (DayJournal:
		# the indicators, on data charts); its menu goes as the tools' do
		self.backfn = None
		view.spacekey = self.quick
		self.addSeparator()
		self.colorbtn = QToolButton(self)
		self.colorbtn.setToolTip("the color for drawing, and for what is selected")
		self.colorbtn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
		cm = QMenu(self.colorbtn)
		for name, c in COLORS:
			a = cm.addAction(colorswatch(c), name)
			a.triggered.connect(lambda _=False, c=c: self.setcolor(c))
		cm.addSeparator()
		cm.addAction("Other…").triggered.connect(self.othercolor)
		self.colorbtn.setMenu(cm)
		self.addWidget(self.colorbtn)
		self.widthbox = QComboBox()
		self.widthbox.setToolTip("the line width, and of the lines selected")
		for w in WIDTHS:
			self.widthbox.addItem(f"{w:g} px", w)
		self.widthbox.setCurrentIndex(WIDTHS.index(view.width) if view.width in WIDTHS else 0)
		self.widthbox.activated.connect(lambda i: self.view.setwidth(self.widthbox.itemData(i)))
		self.addWidget(self.widthbox)
		self.dashbox = QComboBox()
		self.dashbox.setToolTip("the line style, and of the lines selected")
		for line, name, d in DASHES:
			self.dashbox.addItem(f"{line} {name}", d)
		self.dashbox.activated.connect(lambda i: self.view.setdash(self.dashbox.itemData(i)))
		self.addWidget(self.dashbox)
		self.sizebox = QComboBox()
		self.sizebox.setToolTip("the text size of text boxes, labels and fib levels, and of the ones selected")
		for z in TEXTSIZES:
			self.sizebox.addItem(f"Aa {z}", float(z))
		size = fibsettings().value("textsize", view.textsize)
		try:
			view.textsize = float(size)
		except (TypeError, ValueError):
			pass
		i = self.sizebox.findData(float(view.textsize))
		self.sizebox.setCurrentIndex(i if i >= 0 else TEXTSIZES.index(TEXTSIZE))
		self.sizebox.activated.connect(self.sizepicked)
		self.addWidget(self.sizebox)
		self.addSeparator()
		u = view.undo
		self.undoact = QAction("Undo", self)
		self.undoact.setShortcut(QKeySequence.StandardKey.Undo)
		self.undoact.triggered.connect(u.undo)
		self.redoact = QAction("Redo", self)
		self.redoact.setShortcut(QKeySequence.StandardKey.Redo)
		self.redoact.triggered.connect(u.redo)
		u.canUndoChanged.connect(self.undoact.setEnabled)
		u.canRedoChanged.connect(self.redoact.setEnabled)
		u.undoTextChanged.connect(self.undotext)
		u.redoTextChanged.connect(self.redotext)
		self.undoact.setEnabled(False)
		self.redoact.setEnabled(False)
		self.delact = QAction("Delete", self)
		self.delact.setToolTip("delete the drawings selected (Del on the image)")
		self.delact.triggered.connect(view.deleteselected)
		self.clearact = QAction("Clear", self)
		self.clearact.setToolTip("delete every drawing on this image (it can be undone)")
		self.clearact.triggered.connect(view.clearall)
		for a in (self.undoact, self.redoact, self.delact, self.clearact):
			self.addAction(a)
		for a, kind in ((self.undoact, "undo"), (self.redoact, "redo"), (self.delact, "delete")):	# compact: icons
			a.setIcon(glyph(kind, self.palette().color(QPalette.ColorRole.ButtonText)))
			w = self.widgetForAction(a)
			if w is not None:
				w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
		self.clearact.setIcon(glyph("clear", self.palette().color(QPalette.ColorRole.ButtonText)))
		self.addSeparator()
		self.copyimgact = QAction("Copy", self)
		self.copyimgact.setToolTip("copy the image, with its drawings, to paste it in other programs (⇧⌘C)")
		self.copyimgact.setShortcut(QKeySequence("Ctrl+Shift+C"))
		self.copyimgact.triggered.connect(self.copyimage)
		self.addAction(self.copyimgact)
		self.copyimgact.setIcon(glyph("copy", self.palette().color(QPalette.ColorRole.ButtonText)))
		# the crosshair is always on; Hide hides all the drawings, and Show brings them back
		view.setcrosshair(True)
		view.fibform = self.fibform	# a double click on a fib changes its levels
		view.presetmenu = self.presetmenu	# the right button on a drawing
		view.menunames = lambda kind: tuple(self.shapesets(kind))
		self.hideact = QAction("Hide", self)
		self.hideact.setToolTip("hide all the drawings, to see the image as it is (H on the image); "
			"they are kept, and drawing shows them again")
		self.hideact.triggered.connect(view.togglehidden)
		view.hiddenchanged.connect(self.hiddenchanged)
		self.addAction(self.hideact)
		self.hiddenchanged(False)	# its eye
		view.scene().selectionChanged.connect(self.selchanged)
		self.setcolor(view.color, apply=False)
		self.selchanged()

	def copyimage(self):
		if self.view.copyimage():
			sb = self.view.window().findChild(QStatusBar)
			if sb is not None:
				sb.showMessage("Image copied", 3000)

	def hiddenchanged(self, hidden):
		self.hideact.setText("Show" if hidden else "Hide")
		self.hideact.setIcon(glyph("eyeoff" if hidden else "eye", self.palette().color(QPalette.ColorRole.ButtonText)))
		self.hideact.setToolTip("show the drawings again (H on the image)" if hidden else
			"hide all the drawings, to see the image as it is (H on the image); they are kept, and drawing shows them again")

	def fibsets(self):
		"""the levels in the menu, built-in (as edited) and saved: {name:
		{levels, diagonal, from2, and width and dash when set}}"""
		sets = builtinsets("fib")
		for n, v in savedfibs().items():
			sets.setdefault(n, v)
		return sets

	def mkfibmenu(self):
		a = self.toolacts["fib"]
		m = QMenu(self)
		g = QActionGroup(m)
		self.fibacts = {}
		mine = [n for n in savedfibs() if n not in FIBSETS]
		for name, f in self.fibsets().items():
			if mine and name == mine[0]:
				m.addSeparator()
			x = m.addAction(f"{name}: {fmtlevels(f['levels'])}")
			x.triggered.connect(lambda _=False, n=name: self.setfib(n))
			self.fibacts[name] = x
		m.addSeparator()
		x = m.addAction("Custom…")
		x.setToolTip("your own levels; give them a name to keep them in this menu")
		x.triggered.connect(lambda _=False: self.setfib("Custom"))
		self.fibacts["Custom"] = x
		for x in self.fibacts.values():
			x.setCheckable(True)
			g.addAction(x)
		self.editsavedact(m, "fib", True)
		self.setmenu(a, m)
		if getattr(self, "fibname", None) not in self.fibacts:
			self.fibname = "OTE"
		self.fibacts[self.fibname].setChecked(True)
		f = self.fibsets().get(self.fibname)
		if f is not None:	# the next fibs, as the set is now (it may have been edited)
			v = self.view
			v.fiblevels, v.fibdiagonal, v.fibfrom2, v.fibstyle = list(f["levels"]), f["diagonal"], f["from2"], fibstyle(f)

	def setmenu(self, a, m):
		old = a.menu()
		a.setMenu(m)
		if old is not None:
			old.deleteLater()
		b = self.widgetForAction(a)
		if b is not None:
			b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

	def editsavedact(self, m, kind, on):
		x = m.addAction("Edit Saved…")
		x.setToolTip("edit the built-in ones, and edit, rename or remove the ones saved (sorted by name)")
		x.setEnabled(on)
		x.triggered.connect(lambda _=False: self.editsaved(kind))

	def builtin(self, kind):
		"""the names in the menu of kind that are not saved ones"""
		if kind == "fib":
			return tuple(FIBSETS) + ("Custom",)
		return ("Plain",) + tuple(BUILTINLOOKS.get(kind, {}))

	def editsaved(self, kind):
		dlg = SavedDialog(kind, self.builtin(kind), self.window(), editor=self.editpreset)
		self.saveddlg = dlg	# for the tests
		if dlg.exec() == QDialog.DialogCode.Accepted:
			setsaved(kind, dlg.result_())
			setedited(kind, dlg.edited_())
			self.remakemenu(kind)
			for old, new in dlg.applied:
				self.relookdrawings(kind, old, new)
			self.reuse(kind)
		dlg.deleteLater()
		self.saveddlg = None

	def relookdrawings(self, kind, old, new):
		"""the drawings of kind with look old get look new: those shown
		(undoable) and, through relookfn, those in the files"""
		for v in (self.viewsfn() if self.viewsfn is not None else [self.view]):
			v.applylook(kind, old, new)
		if self.relookfn is not None:
			self.relookfn(kind, old, new)

	def reuse(self, kind):
		"""the look of kind in use may have been edited: draw with it as it
		is now (not the drawings selected)"""
		if kind == "fib" and self.fibname in self.fibsets():
			f = self.fibsets()[self.fibname]
			self.view.fiblevels, self.view.fibdiagonal, self.view.fibfrom2 = list(f["levels"]), f["diagonal"], f["from2"]
			self.view.fibstyle = fibstyle(f)
		elif kind != "fib" and self.shapenames.get(kind) in self.shapesets(kind):
			self.view.setpreset(kind, self.shapesets(kind)[self.shapenames[kind]])

	def editlooks(self):
		"""Edit Looks (LooksDialog): the looks picked get the changes, kept
		as Edit Saved keeps them, and the drawings with them too if asked"""
		dlg = LooksDialog(self.window())
		self.looksdlg = dlg	# for the tests
		dlg.applied.connect(lambda: self.applylooks(dlg.picked(), dlg.changes(), dlg.drawingsbox.isChecked(), dlg.kinds()))
		dlg.exec()
		dlg.deleteLater()
		self.looksdlg = None

	def applylooks(self, looks, changes, drawings, kinds=()):
		"""looks, [(kind, name, built-in)], get changes, {key: value}, kept;
		with drawings, the drawings made with each look (lookmark) get the
		changes too, and every drawing of kinds, whatever its look. The
		looks changed: [(kind, old, new)]"""
		done = []
		for kind in LOOKKINDS:
			mine = [(n, b) for k, n, b in looks if k == kind]
			if not mine or not changes:
				continue
			sets, fixed, builtins = dict(saved(kind)), edited(kind), builtinsets(kind)
			for name, builtin in mine:
				kept = fixed if builtin else sets
				old = builtins.get(name) if builtin else sets.get(name)	# a built-in one as edited
				if old is None:
					continue
				new = changedlook(kind, old, changes)
				if new != old:
					kept[name] = new
					done.append((kind, old, new))
			setsaved(kind, sets)
			setedited(kind, fixed)
			self.remakemenu(kind)
			self.reuse(kind)
		if drawings:
			for kind, old, new in done:
				if kind not in kinds:
					self.relookdrawings(kind, lookmark(kind, old), changedlook(kind, {}, changes))
			for kind in kinds:	# every one: no look to have ({})
				mine = changedlook(kind, {}, changes)
				if mine:
					self.relookdrawings(kind, {}, mine)
		return done

	def editpreset(self, kind, preset):
		"""the form for a look saved of kind (the levels of a fib), to change
		it: the new one, or None"""
		if kind == "fib":
			style = self.fibdefaults(preset)
			r = self.fibform(preset["levels"], preset["diagonal"], named=False, from2=preset.get("from2", False),
				style=style)
			if r is None:
				return None
			return self.fibkept(r, style, preset)
		from PySide6.QtCore import QPointF, QRectF
		from util.drawing import CircleShape, LineShape, RectShape, TextShape
		from util.viewer import RectDialog, ShapeDialog, TextDialog
		d = {k: v for k, v in preset.items() if k not in ("color", "width")}
		args = (preset.get("color", DRAWCOLOR), float(preset.get("width", 2)))
		try:
			if kind == "text":
				d.setdefault("size", self.view.textsize)
				it = TextShape(QPointF(0, 0), "Text", args[0], d.pop("size"), **d)
			elif kind == "rect":
				it = RectShape(QRectF(0, 0, 100, 50), *args, **d)
			elif kind == "circle":
				it = CircleShape(QRectF(0, 0, 100, 50), *args, **d)
			else:
				it = LineShape(QPointF(0, 0), QPointF(100, 0), *args, kind == "arrow", **d)
		except TypeError:
			return None
		dlg = {"rect": RectDialog, "text": TextDialog}.get(kind, ShapeDialog)(it, self.window())
		dlg.namebox.setText("")
		form = dlg.layout()
		if hasattr(form, "setRowVisible"):
			form.setRowVisible(dlg.namebox, False)	# it has its name
		self.shapedlg = dlg	# for the tests
		ok = dlg.exec() == QDialog.DialogCode.Accepted
		props = dlg.props()
		dlg.deleteLater()
		self.shapedlg = None
		if not ok:
			return None
		new = dict(preset)
		new.update({k: v for k, v in props.items() if k in SHAPEKEYS[kind]})
		return {k: new[k] for k in SHAPEKEYS[kind] if k in new}

	def remakemenu(self, kind):
		if kind == "fib":
			self.mkfibmenu()
		else:
			self.mkshapemenu(kind)

	def shapesets(self, kind):
		"""the looks in the menu of kind, built-in and saved: {name: properties}"""
		sets = builtinsets(kind)
		for n, v in savedshapes(kind).items():
			sets.setdefault(n, v)
		return sets

	def mkshapemenu(self, kind):
		"""the menu of the tool for kind (rect, line, arrow, circle): a plain
		one, the built-in looks (rectangles) and the ones saved"""
		a = self.toolacts[kind]
		m = QMenu(self)
		g = QActionGroup(m)
		acts = self.shapeacts[kind] = {}
		sets = self.shapesets(kind)
		mine = [n for n in savedshapes(kind) if n not in self.builtin(kind)]
		plain = {"rect": "Plain: just the border", "text": "Plain: the color and size chosen, framed"}.get(kind,
			"Plain: the color, width and style chosen")
		for name in ("Plain",) + tuple(sets):
			if mine and name == mine[0]:
				m.addSeparator()
			x = m.addAction(plain if name == "Plain" else name)
			if name != "Plain":
				x.setIcon(lookswatch(sets[name], kind))
			x.setCheckable(True)
			g.addAction(x)
			x.triggered.connect(lambda _=False, n=name: self.setshape(kind, n))
			acts[name] = x
		m.addSeparator()
		how = "right click it, Look…" if kind == "text" else "double click it"
		h = m.addAction(f"To save one: {how} and give it a name")
		h.setEnabled(False)
		self.editsavedact(m, kind, bool(mine) or bool(builtinsets(kind)))
		self.setmenu(a, m)
		if self.shapenames.get(kind) not in acts:
			self.shapenames[kind] = "Plain"
			self.view.setpreset(kind, None)
		acts[self.shapenames[kind]].setChecked(True)
		if kind == "rect":	# the names used before
			self.rectacts, self.rectname = acts, self.shapenames[kind]

	def shapesaved(self, kind, name, preset):
		"""a shape was saved with a name in its form: keep it in the menu
		(a built-in name replaces that one, as edited)"""
		if name in builtinsets(kind):
			e = edited(kind)
			e[name] = {k: preset[k] for k in SHAPEKEYS[kind] if k in preset}
			setedited(kind, e)
		else:
			saveshape(kind, name, preset)
		self.remakemenu(kind)

	def keepfib(self, name, levels, diagonal, from2=False, style=None):
		"""keep fib levels under name in the menu: a built-in name replaces
		that set, as edited"""
		if name in FIBSETS:
			e = edited("fib")
			e[name] = fibpreset({"levels": list(levels), "diagonal": diagonal, "from2": from2, **(style or {})})
			setedited("fib", e)
		else:
			savefib(name, levels, diagonal, from2, style)

	def usepreset(self, kind, name):
		"""a look (name) given to drawings of kind from their menu: the next
		ones of kind are drawn with it too, until another, or the plain one,
		is picked; the drawings selected are left as they are"""
		if kind == "fib":
			f = self.fibsets().get(name)
			if f is None or name not in self.fibacts:
				return
			self.fibname = name
			self.fibacts[name].setChecked(True)
			v = self.view
			v.fiblevels, v.fibdiagonal, v.fibfrom2, v.fibstyle = list(f["levels"]), f["diagonal"], f["from2"], fibstyle(f)
			return
		preset = self.shapesets(kind).get(name)
		if preset is None or name not in self.shapeacts.get(kind, {}):
			return
		self.shapenames[kind] = name
		self.shapeacts[kind][name].setChecked(True)
		if kind == "rect":
			self.rectname = name
		self.view.presets[kind] = dict(preset)
		if kind == "rect":
			self.view.rectpreset = self.view.presets[kind]

	def setshape(self, kind, name):
		"""draw shapes of kind with the look name (Plain, built-in or saved);
		the ones selected change to it"""
		self.shapenames[kind] = name
		self.shapeacts[kind][name].setChecked(True)
		if kind == "rect":
			self.rectname = name
		self.view.setpreset(kind, self.shapesets(kind).get(name))
		self.view.settool(kind)	# picked to draw one (those selected change too)

	def setfib(self, name):
		"""use the levels of set name for the fibs, asking for the custom ones"""
		diagonal = from2 = False
		style = {}
		if name == "Custom":
			rows, diagonal, from2 = customrows()
			start = self.fibdefaults()
			dlg = FibDialog(rows, diagonal, self.window(), taken=tuple(self.fibsets()) + ("Custom",), from2=from2, style=start)
			sel = [it for it in self.view.scene().selectedItems() if isinstance(it, FibShape)]
			old = [(it, list(it.levels), it.diagonal, it.from2, {k: getattr(it, k) for k in STYLEKEYS}) for it in sel]
			def show():	# the fibs selected show the levels as they are edited
				r = dlg.shown()
				for it, *_ in old if r else ():
					it.setlevels(*r)
					if dlg.style() != start:
						it.setprops(dict(zip(STYLEKEYS, dlg.style())))
			dlg.changed.connect(show)
			self.fibdlg = dlg	# for the tests
			ok = dlg.exec()
			rows, diagonal, from2, saveas, picked = dlg.rows(), dlg.diagonal(), dlg.from2(), dlg.name(), dlg.style()
			dlg.deleteLater()
			self.fibdlg = None
			for it, lv, dg, f2, st in old:	# back as they were: the change is one undo step
				it.setlevels(lv, dg, f2)
				it.setprops(st)
			if not ok:
				self.fibacts[self.fibname].setChecked(True)
				return
			fibsettings().setValue("customfibrows", json.dumps({"rows": rows, "diagonal": diagonal, "from2": from2}))
			levels = rowlevels(rows)
			style = fibstyle(self.fibkept((levels, diagonal, from2) + picked, start))
			if saveas:
				self.keepfib(saveas, levels, diagonal, from2, style)
				self.fibname = saveas
				self.mkfibmenu()
				name = saveas
		else:
			f = self.fibsets()[name]
			levels, diagonal, from2, style = f["levels"], f["diagonal"], f["from2"], fibstyle(f)
		self.fibname = name
		self.fibacts[name].setChecked(True)
		self.view.setfiblevels(levels, diagonal, from2, style)
		self.view.settool("fib")	# picked to draw one (those selected change too)

	def fibdefaults(self, preset=None):
		"""the look (STYLEKEYS) a fib set's form starts with: what it has,
		else the bar's"""
		preset = preset or {}
		v = self.view
		bar = {"width": v.width, "dash": v.dash, "color": v.color, "size": float(v.textsize), "labelat": "right",
			"style": FibShape.STYLE, "label": ""}
		return tuple(preset.get(k, bar[k]) for k in STYLEKEYS)

	def fibkept(self, r, style, preset=None):
		"""the fib set to keep from what its form gave, r: its look only
		once it has one of its own (changed in the form, or had before)"""
		preset = preset or {}
		f = {"levels": r[0], "diagonal": bool(r[1]), "from2": bool(r[2])}
		look = tuple(r[3:3 + len(STYLEKEYS)])
		if look != tuple(style) or any(k in preset for k in STYLEKEYS):
			f.update(dict(zip(STYLEKEYS, look)))
		return f

	def fibform(self, levels, diagonal, named=True, show=None, from2=False, style=None, extend=None, more=None):
		"""ask for other levels for a fib drawn with these: (levels,
		diagonal, from2), or None. A name given keeps them in the menu too
		(named: the form asks for one). show(levels, diagonal, from2), if
		given, is called on every change that gives levels, to show them
		while the form is open. With style, the look of the fib (STYLEKEYS), it
		asks for those too, and they go after from2 in what it gives and
		in what show gets; with extend, whether the fib goes on to the
		right edge, it asks for that too, and it goes last. more(form), if
		given, adds rows of its own to the form (see viewer.addrow)"""
		rows = [(l in levels, f"{l:g}") for l in sorted(set(FIBALL) | set(levels))][:FIBROWS]
		rows += [(False, "")] * (FIBROWS - len(rows))
		dlg = FibDialog(rows, diagonal, self.window(), taken=tuple(self.fibsets()) + ("Custom",), from2=from2, style=style,
			extend=extend)
		dlg.setWindowTitle("Fib Levels")
		if not named:
			dlg.namerow.setVisible(False)
		if more is not None:
			more(dlg)
		if show is not None:
			dlg.changed.connect(lambda: (lambda r: r and show(*r, *dlg.style(), *dlg.extended()))(dlg.shown()))
		self.fibdlg = dlg	# for the tests
		ok = dlg.exec()
		rows, diagonal, from2, saveas, picked = dlg.rows(), dlg.diagonal(), dlg.from2(), dlg.name(), dlg.style()
		picked += dlg.extended()
		dlg.deleteLater()
		self.fibdlg = None
		if not ok:
			return None
		levels = rowlevels(rows)
		if saveas:
			self.keepfib(saveas, levels, diagonal, from2, dict(zip(STYLEKEYS, picked)))
			self.mkfibmenu()
		return (levels, diagonal, from2) + picked

	def presetmenu(self, m, kind, items):
		"""fill menu m, the context menu of the drawings items of kind, with
		the configurations of that kind in the bar's menu: the fib levels,
		or the looks built-in and saved; picking one changes items to it.
		The one they have is checked"""
		g = QActionGroup(m)
		if kind == "fib":
			sets = self.fibsets()
			had = fibsetof(sets, items)
			for name, f in sets.items():
				x = m.addAction(f"{name}: {fmtlevels(f['levels'])}")
				x.setCheckable(True)
				st = fibstyle(f)
				x.setChecked(name == had)
				x.triggered.connect(lambda _=False, f=f, st=st, n=name:
					(self.view.applyfib(items, f["levels"], f["diagonal"], f["from2"], st), self.usepreset("fib", n)))
				g.addAction(x)
			return
		if kind not in SHAPEKEYS:
			return
		if kind == "text":
			x = m.addAction("Look…")
			x.setToolTip("its color, size, style, frame and background; give it a name to keep it in the Text menu")
			x.triggered.connect(lambda _=False: self.view.editshape(items[0]))
			m.addSeparator()
		for name, preset in self.shapesets(kind).items():
			x = m.addAction(name)
			x.setCheckable(True)
			x.setChecked(all(getattr(it, k, None) == v for it in items for k, v in preset.items()))
			x.triggered.connect(lambda _=False, p=dict(preset), n=name:
				(self.view.applypreset(items, p), self.usepreset(kind, n)))
			g.addAction(x)
		if m.isEmpty():
			x = m.addAction(f"No saved {SHAPENAMES[kind].lower()}s: double click it to save its look")
			x.setEnabled(False)

	def setbuttonstyle(self, style):
		"""show the buttons with their icons and text, their icons only, or
		their text only; a button without an icon keeps its text, undo,
		redo and delete keep to their icons unless it is text only, and the
		line style shows its line, its name or both"""
		compact = (self.undoact, self.redoact, self.delact, self.detachact)
		applystyle(self, style, compact)
		for i, (line, name, _) in enumerate(DASHES):	# its line, its name or both
			self.dashbox.setItemText(i, {"both": f"{line} {name}", "text": name}.get(style, line))
		fm = self.dashbox.fontMetrics()	# as wide as its widest text
		widest = max(fm.horizontalAdvance(self.dashbox.itemText(i)) for i in range(self.dashbox.count()))
		self.dashbox.setFixedWidth(widest + 44)

	def detach(self):
		"""move the bar to a window of its own that stays on top"""
		if self.floating is not None:
			return
		win = self.window()
		if isinstance(self.parentWidget(), QMainWindow):
			self.home = (self.parentWidget(), self.parentWidget().toolBarArea(self))
			self.parentWidget().removeToolBar(self)
		else:
			lay = findlayout(self.parentWidget().layout(), self)
			self.home = (lay, lay.indexOf(self)) if lay is not None else None
		for a in (self.undoact, self.redoact, self.copyimgact):
			win.addAction(a)	# their keys still work in the window
		f = self.floating = FloatBar(self, win)
		f.layout().addWidget(self)
		self.show()
		f.adjustSize()
		pos = fibsettings().value("floatpos")
		if pos is not None:
			f.move(pos)
		else:
			f.move(win.mapToGlobal(win.rect().topLeft()) + win.rect().center() / 4)
		f.show()
		self.detachact.setChecked(True)

	def attach(self):
		"""put the bar back where it was"""
		f = self.floating
		if f is None:
			return
		fibsettings().setValue("floatpos", f.pos())
		self.floating = None
		home, self.home = self.home, None
		if home is not None and isinstance(home[0], QMainWindow):
			home[0].addToolBar(home[1], self)
		elif home is not None:
			home[0].insertWidget(home[1], self)
		self.show()
		f.hide()
		f.deleteLater()
		self.detachact.setChecked(False)

	def sizepicked(self, i):
		z = self.sizebox.itemData(i)
		fibsettings().setValue("textsize", z)
		self.view.settextsize(z)

	def undotext(self, t):
		self.undoact.setToolTip(f"undo {t.lower()}" if t else "undo")

	def redotext(self, t):
		self.redoact.setToolTip(f"redo {t.lower()}" if t else "redo")

	def setcolor(self, c, apply=True):
		if apply:
			self.view.setcolor(c)
		else:
			self.view.color = c
		self.colorbtn.setIcon(colorswatch(c))
		self.colorbtn.setText("Color")

	def othercolor(self):
		"""ask for another color; the drawings selected show it while asking"""
		old = [(it, it.color, it.width) for it in self.view.scene().selectedItems()]
		def show(c):
			for it, _, w in old:
				it.setstyle(c, w)
		c = pickcolor(self.view.color, self, "Drawing color", show)
		for it, c0, w in old:
			it.setstyle(c0, w)
		if c:
			self.setcolor(c)

	def quick(self, at):
		"""show the tools at global point at (the space bar on the image), for
		one pick; the bar itself stays as it is"""
		if self.quickbar is not None:
			self.quickbar.close()
		self.quickbar = QuickBar(self, at)
		self.quickbar.show()

	def eventFilter(self, obj, ev):
		"""the wheel on a tool's button: the menu of its looks (WheelPick).
		Only a scroll that starts there opens it: the rest of one, that
		macOS sends to where it started, and its coasting (momentum) after
		the finger leaves a Magic Mouse, open nothing. It is the tool under
		the mouse, not the one the event went to: macOS may send a new
		scroll to the button where the last one started"""
		if ev.type() != QEvent.Type.Wheel:
			return super().eventFilter(obj, ev)
		ph = ev.phase()
		if ph == Qt.ScrollPhase.ScrollBegin:
			self.scrollstarts = True
		going = ph in (Qt.ScrollPhase.ScrollBegin, Qt.ScrollPhase.ScrollUpdate)
		starts = ph == Qt.ScrollPhase.NoScrollPhase or (going and self.scrollstarts)
		if starts and ev.angleDelta().y():
			self.scrollstarts = False
			self.looks(underat(obj, ev.globalPosition().toPoint()))
		elif ph in (Qt.ScrollPhase.ScrollEnd, Qt.ScrollPhase.ScrollMomentum):
			self.scrollstarts = False
		return True	# not to the bar

	def looks(self, b):
		"""pop up the menu of looks of tool button b, if it is one that has
		them (WheelPick)"""
		if not isinstance(b, QToolButton) or (b.defaultAction() not in self.toolacts.values()
				and (self.frontact is None or b.defaultAction() is not self.frontact)):
			return
		m = b.defaultAction().menu()
		if m is not None and self.wheelpick is None and any(x.isCheckable() for x in m.actions()):
			WheelPick(self, m, b)

	def setmagnet(self, on):
		"""the magnet button pressed: kept for the other charts too"""
		if on != self.view.magnet:
			self.view.setmagnet(on)

	def magnetchanged(self, on):
		self.magnetact.setChecked(on)
		if on != ismagnet():
			fibsettings().setValue(MAGNETKEY, on)

	def showEvent(self, ev):
		"""the bar of another pane shown: its view takes the magnet as left"""
		super().showEvent(ev)
		on = ismagnet()
		if on != self.view.magnet:
			self.view.setmagnet(on)

	def toolchanged(self, tool):
		a = self.toolacts.get(tool)
		if a is not None:
			a.setChecked(True)

	def selchanged(self):
		try:
			sel = self.view.scene().selectedItems()
		except RuntimeError:
			return
		self.delact.setEnabled(bool(sel))

def underat(b, p):
	"""the button of b's toolbar at global point p, else b"""
	tb = b.parentWidget()
	w = tb.childAt(tb.mapFromGlobal(p)) if tb is not None else None
	return w if w is not None else b

def findlayout(lay, w):
	"""the layout, lay or one inside it, that has w"""
	if lay is None:
		return None
	if lay.indexOf(w) >= 0:
		return lay
	for i in range(lay.count()):
		sub = findlayout(lay.itemAt(i).layout(), w)
		if sub is not None:
			return sub
	return None
