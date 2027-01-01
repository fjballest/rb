from PySide6.QtWidgets import (
	QMainWindow, QLabel, QPushButton, QWidget, QVBoxLayout,
	QHBoxLayout, QSizePolicy, QMessageBox
)
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPalette
from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
import json
import os
from util.busy import busy
from util.upath import showpath
import sys

from data import canonlist
from util import keyhelp, menufill
from util.viewer import ImageView
from util.drawbar import DrawBar, glyph
from util.drawing import relook, relookfiles
from util.winlayout import narrow, windowmenu

# the drawings on a graph are kept next to it, with its name and this extension:
# trade12dax.png -> trade12dax.drw
DRAWEXT = ".drw"

def buttonstyle():
	"""how the buttons show (View ▸ Toolbar): "both" their icons and text,
	"icons" or "text" only"""
	from menus import setting
	st = setting("buttonstyle", "both")
	return st if st in ("both", "icons", "text") else "both"

def drawpath(graph):
	return os.path.splitext(graph)[0] + DRAWEXT

def readdrawing(graph):
	"""the drawing saved for the graph, or None"""
	try:
		with open(drawpath(graph), encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (OSError, ValueError):
		return None

def savedrawing(graph, data):
	"""write the drawing of the graph; None or no shapes removes the file"""
	p = drawpath(graph)
	if not data or not data.get("shapes"):
		if os.path.exists(p):
			os.remove(p)
		return
	tmp = p + ".tmp"
	with open(tmp, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False, indent=1)
	os.replace(tmp, p)

# the view's keys: left/right go through the graphs of the trade, up/down to the
# previous/next trade, home/end to the first/last one
NAVKEYS = {Qt.Key.Key_Left: "less", Qt.Key.Key_Right: "more", Qt.Key.Key_Up: "prev",
	Qt.Key.Key_Down: "next", Qt.Key.Key_Home: "first", Qt.Key.Key_End: "last"}

KEYHELP = (	# what NAVKEYS do, for the ? popup (util/keyhelp.py)
	("←  →", "the previous or next graph of the trade"),
	("↑  ↓", "the previous or next trade"),
	("Home  End", "the first or the last trade"),
)

views = []	# the clones open (see ImageViewer.dup), so they are kept


def asksave(parent, title, text, verb, changes=None):
	"""ask whether to save before verb (Quit, Open, ...): Save (save, then
	verb), Discard (verb without saving) or Cancel, as QMessageBox buttons.
	With changes, a function giving the unsaved changes (lines of text),
	a Show Changes button lists them and asks again."""
	qm = QMessageBox
	while True:
		box = qm(qm.Icon.Question, title, text, qm.StandardButton.Save | qm.StandardButton.Discard | qm.StandardButton.Cancel, parent)
		box.setDefaultButton(qm.StandardButton.Save)
		box.button(qm.StandardButton.Save).setText(f"Save && {verb}")
		box.button(qm.StandardButton.Discard).setText(f"{verb} Without Saving")
		show = box.addButton("Show Changes…", qm.ButtonRole.ActionRole) if changes else None
		box.exec()
		if show is not None and box.clickedButton() is show:
			showchanges(parent, changes())
			continue
		r = box.standardButton(box.clickedButton()) if box.clickedButton() is not None else qm.StandardButton.Cancel
		return r if r in (qm.StandardButton.Save, qm.StandardButton.Discard) else qm.StandardButton.Cancel

def showchanges(parent, lines):
	"""a window listing the unsaved changes, one per line"""
	from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QVBoxLayout
	dlg = QDialog(parent)
	dlg.setWindowTitle("Unsaved changes")
	lay = QVBoxLayout(dlg)
	lay.addWidget(QLabel(f"{len(lines)} unsaved change{'s' if len(lines) != 1 else ''}:"
		if lines else "Nothing differs from what was last saved."))
	txt = QPlainTextEdit("\n".join(lines))
	txt.setReadOnly(True)
	txt.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
	lay.addWidget(txt)
	bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
	bb.rejected.connect(dlg.reject)
	lay.addWidget(bb)
	dlg.resize(640, 360)
	dlg.exec()

def verbof(why):
	"""the button word for asking before why: Quit for "quitting"..."""
	w = why.split()[0] if why else ""
	return {"quitting": "Quit", "opening": "Open", "closing": "Close", "copying": "Copy", "creating": "Create",
		"backing": "Back Up"}.get(w, "Continue")

class ImageViewer(QMainWindow):
	moved = Signal(int)	# asks to show the next (+1) or previous (-1) trade
	jumped = Signal(bool)	# asks to show the first (False) or last (True) trade

	def __init__(self, file, parent=None, x=1400, y=1024, desc='', clone=False):
		"""the graphics window of the trades; a clone (see dup) stays with
		the graphs of its trade and doesn't move to other trades"""
		super().__init__(parent)
		if desc is None:
			desc=''
		self.desc = desc
		self.clone = clone
		self.file_path = ""
		self.files = file
		self.fileno = 0
		self.pending = {}	# graph path -> its drawing not saved yet (None: no drawings)
		self.trade = None	# the trade of the graphs, and its roadbook, for DayJournal
		self.rb = None
		if len(file) > 0 and file[0] != "":
			file = canonlist(file)
			self.file_path = file[0]
		self.notes = QLabel(self.desc)
		self.notes.setWordWrap(True)
		# always three lines high, so the buttons beside it don't move with the notes
		fm = self.notes.fontMetrics()
		m = self.notes.contentsMargins()
		self.notes.setFixedHeight(3*fm.lineSpacing() + m.top() + m.bottom() + 2)
		self.notes.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
		self.notes.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
		self.resize(x, y)

		# --- the graph, with its drawings ---
		self.view = ImageView()
		self.view.navkeys = NAVKEYS
		self.view.keyhelp = KEYHELP
		self.view.navigate.connect(self.navigate)
		self.view.drawchanged.connect(self.drawchanged)
		self.drawbar = DrawBar(self.view, self)
		self.drawbar.relookfn = self.relookall	# Edit All: the graphs' files too
		self.addToolBar(self.drawbar)

		# --- Buttons ---
		self.prev_button = QPushButton("Prev")
		self.next_button = QPushButton("Next")
		self.more_button = QPushButton("More")
		self.zoom_in_button = QPushButton("Zoom +")
		self.zoom_out_button = QPushButton("Zoom -")
		self.fit_button = QPushButton("Fit")
		self.actual_button = QPushButton("Real Size")
		self.preview_button = QPushButton("OS View")
		self.save_button = QPushButton("Save")
		self.save_button.setToolTip("save the drawings (⌘S)")
		self.dup_button = QPushButton("Dup")
		self.dup_button.setToolTip("open another window with this graph, to see several at once")
		self.dj_button = QPushButton("Journal")
		self.dj_button.setToolTip("show the day of this trade in DayJournal, at its entry, "
			"in the journal with data of its instrument")
		if clone:	# it stays with its trade
			for b in (self.prev_button, self.next_button):
				b.setEnabled(False)
				b.setToolTip("this window stays with its trade")

		self.prev_button.clicked.connect(lambda: self.moveTo(-1))
		self.next_button.clicked.connect(lambda: self.moveTo(1))
		self.more_button.clicked.connect(lambda: self.more())
		self.zoom_in_button.clicked.connect(lambda: self.zoom(1.25))
		self.zoom_out_button.clicked.connect(lambda: self.zoom(0.8))
		self.fit_button.clicked.connect(self.enable_fit_mode)
		self.actual_button.clicked.connect(self.actual_size)
		self.preview_button.clicked.connect(self.preview)
		self.save_button.clicked.connect(self.savedrawings)
		self.dup_button.clicked.connect(self.dup)
		self.dj_button.clicked.connect(self.dayjournal)
		self.saveact = QAction("Save", self)
		self.saveact.setShortcut(QKeySequence.StandardKey.Save)
		self.saveact.triggered.connect(self.savedrawings)
		self.addAction(self.saveact)
		keyhelp.install(self, self.view)
		e = self.menuBar().addMenu("&Edit")
		e.addAction(self.drawbar.looksact)	# many looks at once
		if sys.platform == "darwin":	# the menu bar is the screen's: give it the Window menu
			self.menuBar().addMenu(windowmenu(self))
		menufill.watchbar(self.menuBar())

		# the buttons with icons (zoom and the others), styled as View ▸ Toolbar says
		self.zoombuttons = {self.zoom_in_button: "zoomin", self.zoom_out_button: "zoomout",
			self.fit_button: "fit", self.actual_button: "realsize",
			self.prev_button: "prev", self.next_button: "next", self.more_button: "more",
			self.preview_button: "osview", self.dup_button: "dup", self.dj_button: "journal"}
		self.zoomtexts = {b: b.text() for b in self.zoombuttons}
		for b, kind in self.zoombuttons.items():
			b.setIcon(glyph(kind, self.palette().color(QPalette.ColorRole.ButtonText)))
			b.setIconSize(QSize(18, 18))
			if not b.toolTip():
				b.setToolTip(b.text())
		self.setbuttonstyle(buttonstyle())

		# --- Layout ---
		button_layout = QHBoxLayout()
		for b in (self.prev_button, self.next_button, self.more_button, self.actual_button,
				self.fit_button, self.zoom_in_button, self.zoom_out_button, self.preview_button,
				self.save_button, self.dup_button, self.dj_button):
			b.setFocusPolicy(Qt.FocusPolicy.NoFocus)	# the keys go to the graph
			narrow(b)
			button_layout.addWidget(b)
		button_layout.addWidget(self.notes, 1)

		container = QWidget()
		layout = QVBoxLayout(container)
		layout.addLayout(button_layout)
		layout.addWidget(self.view)
		self.setCentralWidget(container)
		self.setimage(self.files)
		self.view.setFocus()
		# fit again once shown, when the view has its real size
		QTimer.singleShot(0, self.enable_fit_mode)

	def updateTitle(self):
		t = ("View " if self.clone else "Trade ") + showpath(self.file_path)
		if len(self.files) >= 2:
			t += f" ({self.fileno+1} of {len(self.files)})"
		if self.pending:
			t += " (unsaved)"
		self.setWindowTitle(t)
		self.save_button.setEnabled(bool(self.pending))
		self.notes.setText(self.desc)
		self.notes.setToolTip(self.desc)	# all of it, when it needs more than three lines

	def preview(self):
		self.view.osview()	# with its drawings

	def relookall(self, kind, old, new):
		"""Edit All of a saved look (see DrawBar.relookfn): the drawings of
		kind with look old on the roadbook's graphs and those of this
		window (their files, saved) get look new, and so do those not
		saved yet; how many"""
		from data import GRAPHSDIR
		dirs = {os.path.dirname(f) for f in self.files if f}
		if self.rb is not None and self.rb.dir:
			dirs.add(os.path.join(self.rb.dir, GRAPHSDIR))
		n = 0
		try:
			for d in sorted(dirs):
				inside = any(d.startswith(e + os.sep) for e in dirs)	# walked with it
				if os.path.isdir(d) and not inside:
					n += relookfiles(d, kind, old, new)
		except OSError as x:
			self.statusBar().showMessage(f"RoadBook: Edit All: can't write a drawing: {x}", 10000)
			return n
		for path, v in list(self.pending.items()):
			if isinstance(v, dict) and v.get("shapes"):
				self.pending[path], k = relook(v, kind, old, new)
				n += k
		self.statusBar().showMessage(f"Edit All: {n} drawing{'s' if n != 1 else ''} given the new look "
			"(the graph shown can be undone; the others are saved)", 10000)
		return n

	def setimage(self, files, no=0, desc=None):
		"""show files[no]; desc None keeps the notes of the trade being shown"""
		self.view.commitedit()	# a text box being edited goes with its graph
		if desc is not None:
			self.desc = desc
		self.files = files
		no = no % len(files) if files else 0
		self.fileno = no
		file = ""
		if len(files) > 0:
			file = files[no]
		self.file_path = file
		self.view.setimage(file, self.drawingof(file) if file else None)
		if not self.view.hasimage():
			self.view.scene().addText(f"no image {self.file_path}")
		self.updateTitle()

	def navigate(self, what):
		if self.clone and what not in ("less", "more"):
			return	# it stays with its trade
		{"less": self.less, "more": self.more, "prev": lambda: self.moveTo(-1),
			"next": lambda: self.moveTo(1), "first": lambda: self.jumpTo(False),
			"last": lambda: self.jumpTo(True)}[what]()

	def more(self):
		self.setimage(self.files, self.fileno+1)

	def less(self):
		self.setimage(self.files, self.fileno-1)

	def moveTo(self, delta):
		self.moved.emit(delta)
		self.updateTitle()

	def jumpTo(self, last):
		self.jumped.emit(last)
		self.updateTitle()

	def dayjournal(self):
		"""DayJournal shows the trade's day, at its entry"""
		import djlink
		t = self.trade
		if t is None:
			QMessageBox.information(self, "DayJournal", "No trade is shown.")
			return
		inst = self.rb.findInstrument(t.instrument) if self.rb is not None else None
		with busy():	# DayJournal may have to start
			err = djlink.goto(t, inst)
		if err:
			QMessageBox.information(self, "DayJournal", err)

	def dup(self):
		"""open a clone of this window, showing the same graph, a bit lower
		and to the right; it can go through the graphs of the trade only"""
		self.view.commitedit()
		w = ImageViewer(self.files, x=self.width(), y=self.height(), desc=self.desc, clone=True)
		w.pending = dict(self.pending)	# the drawings as they are now
		w.trade, w.rb = self.trade, self.rb
		w.setimage(self.files, self.fileno)
		w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
		views.append(w)
		w.destroyed.connect(lambda _=None, w=w: views.remove(w) if w in views else None)
		w.move(self.pos() + QPoint(40, 40))
		w.show()
		return w

	# ---------- Zoom controls ----------
	def setbuttonstyle(self, style):
		"""show the zoom buttons and the drawing tools with their icons and
		text, their icons only, or their text only (View ▸ Toolbar)"""
		self.drawbar.setbuttonstyle(style)
		pal = self.palette().color(QPalette.ColorRole.ButtonText)
		for b, kind in self.zoombuttons.items():
			b.setText("" if style == "icons" else self.zoomtexts[b])
			b.setIcon(glyph(kind, pal) if style != "text" else QIcon())
			narrow(b)
			if style == "icons":
				b.setMinimumWidth(34)

	def zoom(self, factor):
		self.view.zoom(factor)

	def actual_size(self):
		self.view.realsize()

	def enable_fit_mode(self):
		self.view.fit()

	# ---------- Drawings ----------
	def drawchanged(self):
		"""the drawing of the graph shown changed: it is pending until saved"""
		if self.view.loading or not self.view.hasimage():
			return
		path = self.view.path
		data = self.view.drawingdata()
		if data == readdrawing(path):
			self.pending.pop(path, None)	# back as saved
		else:
			self.pending[path] = data
		self.updateTitle()

	def drawingof(self, path):
		"""the drawing of the graph: the one not saved yet, or the one in its file"""
		if path in self.pending:
			return self.pending[path]
		return readdrawing(path)

	def savedrawings(self):
		"""write the drawings not saved yet; False if one could not be"""
		self.view.commitedit()
		ok = True
		for path, data in list(self.pending.items()):
			try:
				savedrawing(path, data)
				self.pending.pop(path)
			except OSError as x:
				ok = False
				QMessageBox.warning(self, "Save", f"Can't save the drawing of {showpath(path)}: {x}")
		self.updateTitle()
		return ok

	def keepdrawings(self, why):
		"""ask what to do with the drawings not saved, before why.
		False if the user cancels"""
		self.view.commitedit()
		if not self.pending:
			return True
		n = len(self.pending)
		qm = QMessageBox
		r = asksave(self, "Unsaved drawings",
			f"The drawings of {n} graph{'s' if n > 1 else ''} are not saved. Save them before {why}?", verbof(why))
		if r == qm.StandardButton.Cancel:
			return False
		if r == qm.StandardButton.Save:
			return self.savedrawings()
		self.pending = {}
		self.setimage(self.files, self.fileno)	# as saved
		return True

	def closeEvent(self, ev):
		if not self.keepdrawings("closing the graphs"):
			ev.ignore()
			return
		ev.accept()
