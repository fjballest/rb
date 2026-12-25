#
# The trade form (TradeEdit): a trade's data, notes, features and charts.
# Charts dropped on it are read with OCR in a process of its own
# (util/ocrworker.py), so the form keeps working, and the one with most
# trade data fills in what is still empty (graphocr.py tells the fields
# from the text read). A new trade shows the capture read at the right
# of the form (CaptureView), on the trade, to look at what the OCR missed.
#
import os
import sys
from datetime import date

from PySide6.QtCore import QDate, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
	QAbstractItemView, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
	QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QTimeEdit,
	QGraphicsView, QSizePolicy, QVBoxLayout, QWidget
)

from checklist import CheckBoxGroup
import addedtrades
from data import Dir, Trade
from graphocr import TradeOCR
from menus import trashdropped
from util.busy import Busy
from util.upath import showpath
from util.viewer import ImageView
from util import ocrworker


class FileDropLineEdit(QLineEdit):
	dropped = Signal(list)	# paths of the files dropped

	def __init__(self, parent=None):
		super().__init__(parent)
		self.setAcceptDrops(True)
	def dragEnterEvent(self, event):
		if event.mimeData().hasUrls():
			self.setPlaceholderText("Drop your PNG here")
			event.acceptProposedAction()
		else:
			event.ignore()
	def dropEvent(self, event):
		if event.mimeData().hasUrls():
			self.dropped.emit([x.toLocalFile() for x in event.mimeData().urls()])
			event.acceptProposedAction()
		else:
			event.ignore()

def mkindouble(txt, v=None):
	x = QLineEdit()
	x.setPlaceholderText(txt)
	if v:
		x.setText(f"{v}")
	q = QDoubleValidator()
	q.setNotation(QDoubleValidator.Notation.StandardNotation)
	x.setValidator(q)
	return x

def mkintxt(txt, v=None):
	x = QPlainTextEdit()
	x.resize(420,50)
	x.setPlaceholderText(txt)
	if v:
		x.setPlainText(f"{v}")
	return x

def pairrow(w1, label, w2, grow=False):
	"""a row with two fields: w1, then label and w2; with grow both
	take the width left, otherwise it is left empty at the end"""
	row = QHBoxLayout()
	row.setContentsMargins(0, 0, 0, 0)
	row.addWidget(w1, 1 if grow else 0)
	row.addSpacing(12)
	row.addWidget(QLabel(label))
	row.addWidget(w2, 1 if grow else 0)
	if not grow:
		row.addStretch(1)
	return row

def nborzero(q):
	try:
		return float(q)
	except (TypeError, ValueError):
		return 0.0

def getstr(txt):
	try:
		return str(txt).strip().replace("\n", " ")
	except Exception:
		return ""

CAPTUREMARGIN = 0.15	# room around the trade shown in a capture, in parts of its size

class CaptureView(ImageView):
	"""a capture to look at, not to draw on: zooms and moves as the
	graphics window, starting on the trade when it is known (showtrade)"""

	def __init__(self, parent=None):
		super().__init__(parent)
		self.trade = None	# the part of the image fit shows, None for all of it
		self.hint = QSize()	# its size to start with, that of the form

	def sizeHint(self):
		return self.hint if self.hint.isValid() else super().sizeHint()

	def showtrade(self, area):
		"""start on area (x0, y0, x1, y1) of the image, with some room
		around it; unless it was zoomed or moved meanwhile"""
		x0, y0, x1, y1 = area
		mx, my = CAPTUREMARGIN * (x1 - x0), CAPTUREMARGIN * (y1 - y0)
		r = QRectF(x0 - mx, y0 - my, x1 - x0 + 2 * mx, y1 - y0 + 2 * my)
		self.trade = r.intersected(self.sceneRect())
		if self.mode == "fit":
			self.fit()

	def fit(self, keep=False):
		if self.trade is None or self.trade.isEmpty():
			super().fit(keep)
			return
		self.mode = "fit"
		self.dstep = 0
		self.fitInView(self.trade, Qt.AspectRatioMode.KeepAspectRatio)
		self.refreshcross()

	def setimage(self, path, drawing=None, key=None):
		self.trade = None
		self.mode = "fit"
		super().setimage(path, drawing, key)

	def keyPressEvent(self, ev):
		QGraphicsView.keyPressEvent(self, ev)	# no drawing tools


class TradeEdit(QDialog):
	changed = Signal()	# the trade was saved into the roadbook

	def __init__(self, rb, t=None, filepath=None):
		super(TradeEdit, self).__init__()
		if filepath == False or filepath == True:
			filepath = None
		self.setWindowTitle(f"Trade {t.trade}" if t else "Trade")
		self.rb = rb
		self.t = t
		self.tOCR = None
		self.ocrworker = None	# reading the charts dropped
		self.ocrtexts = []	# the text read from the captures dropped
		self.dropped = set()	# the captures dropped (not typed), which may go to the Trash once copied
		self.isnew = t is None or not any(x is t for x in rb.trades)
		if t is not None and t.trade <= 0:
			t.trade = rb.nextId()
		self.formGroupBox = QGroupBox("Data:")

		self.instrbox = QComboBox()
		self.instrbox.addItems(rb.instrumentNames())
		self.instrbox.setEditable(True)
		if t:
			self.instrbox.setCurrentText(t.instrument)
		else:	# empty, for the charts dropped to fill in
			self.instrbox.setCurrentIndex(-1)

		self.setupbox = QComboBox()
		self.setupbox.addItems(rb.setupNames())
		self.setupbox.setEditable(True)
		self.lastsetup = None
		if t:
			self.setupbox.setCurrentText(t.setup)
			self.lastsetup = t.setup
		else:
			self.setupbox.setCurrentIndex(-1)
		ed = self.setupbox.lineEdit()
		ed.editingFinished.connect(lambda: self.setupchanged(ed.text()))
		td = date.today()
		qt = QDate(td.year, td.month, td.day)
		self.datebox = QDateEdit(date=qt,calendarPopup=True)
		self.datebox.setDate(qt)
		if t:
			self.datebox.setDate(t.datein)

		self.dirbox = QComboBox()
		self.dirbox.addItems(["Long", "Short"])
		if t:
			if t.dir == Dir.Long:
				self.dirbox.setCurrentText("Long")
			else:
				self.dirbox.setCurrentText("Short")

		# the trade's type: a new one takes that of the last trade
		import query
		self.types = query.tradetypes()
		self.typebox = QComboBox()
		for k, n in self.types.items():
			self.typebox.addItem(f"{k}  {n}", k)
		cur = None if self.isnew else t.type
		if cur is None:
			cur = rb.trades[-1].type if rb.trades else "D"
		if cur not in self.types:
			self.typebox.addItem(cur, cur)
		self.typebox.setCurrentIndex(self.typebox.findData(cur))

		self.sizebox = mkindouble("contracts", t.lots if t else None)

		self.timeinbox = QTimeEdit()
		if t:
			self.timeinbox.setTime(t.timein)

		self.timeoutbox = QTimeEdit()
		if t:
			self.timeoutbox.setTime(t.timeout)

		self.tpbox = mkindouble("TP Δpts", t.tp if t else None)
		self.stopbox = mkindouble("Stop Δpts", t.stop if t else None)
		self.outbox = mkindouble("Out Δpts", t.out if t else None)

		# to compute tp/stop/pts if we know points in/out/stop
		self.ptsinbox = mkindouble("TP at")
		self.ptsoutbox = mkindouble("Out at")
		self.ptsstopbox = mkindouble("Stop at")

		self.eurosbox = mkindouble("euros out", t.euros if t else None)
		self.grafbox = FileDropLineEdit()
		self.grafbox.dropped.connect(self.adddropped)
		self.grafbox.setPlaceholderText("drop your PNGs into this form")
		if t and t.graf is not None and len(t.graf) > 0:
			self.grafbox.setText(';'.join(map(showpath, t.graf)))

		self.notesbox = mkintxt("your notes", t.notes if t else None)
		self.tagsbox = QLineEdit("; ".join(sorted(t.tags or ())) if t else "")
		self.tagsbox.setPlaceholderText("tags, separated by ;")
		self.tagsbox.setToolTip("words to search and filter by (tag:word or #word), "
			"as the features and the #tags written in the notes")

		layout = QFormLayout()
		layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
		# pairs of fields share a row, now the form is wider
		layout.addRow(QLabel("Type"), pairrow(self.typebox, "Dir", self.dirbox))
		layout.addRow(QLabel("Instrument"),
			pairrow(self.instrbox, "Setup", self.setupbox, True))
		layout.addRow(QLabel("Date"), self.datebox)
		layout.addRow(QLabel("Time In"),
			pairrow(self.timeinbox, "Time Out", self.timeoutbox))
		layout.addRow(QLabel("Size"), self.sizebox)
		layout.addRow(QLabel("TP Δpts"), self.tpbox)
		layout.addRow(QLabel("Stop Δpts"), self.stopbox)
		layout.addRow(QLabel("Out Δpts"), self.outbox)
		layout.addRow(QLabel("Tp at"), self.ptsinbox)
		layout.addRow(QLabel("Out at"), self.ptsoutbox)
		layout.addRow(QLabel("Stop at"), self.ptsstopbox)

		layout.addRow(QLabel("Euros Out"), self.eurosbox)
		layout.addRow(QLabel("Graphics"), self.grafbox)
		# words read from the captures that look like features, to pick
		# the ones AutoFeatures should consider too
		self.tagslist = QListWidget()
		self.tagslist.setToolTip("Words read from the captures that name or look like a feature. "
			"Click the ones AutoFeatures should take into account, as if they were in the notes; click again to drop one.")
		# as wide as its longest tag (see filltags), so notes get the rest
		self.tagslist.setSizePolicy(QSizePolicy.Policy.Fixed,
			QSizePolicy.Policy.Expanding)
		# a click picks a tag or drops it
		self.tagslist.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
		self.tagslist.itemSelectionChanged.connect(self.tagschecked)
		tagsbox = QVBoxLayout()
		tagsbox.setContentsMargins(0, 0, 0, 0)
		tagsbox.addWidget(QLabel("Tags read"))
		tagsbox.addWidget(self.tagslist)
		self.tagspanel = QWidget()
		self.tagspanel.setLayout(tagsbox)
		# its room is kept while hidden, as wide as a typical tag (a feature
		# name), so the window seldom grows once the captures are read
		sp = self.tagspanel.sizePolicy()
		sp.setRetainSizeWhenHidden(True)
		self.tagspanel.setSizePolicy(sp)
		fm = self.tagslist.fontMetrics()
		names = sorted(rb.featureNames(), key=len)
		# the longest names are rare in captures: the 90th percentile
		typical = names[int(0.9*(len(names)-1))] if names else ""
		self.tagsw = fm.horizontalAdvance(typical[:14] or "Mitigation")
		self.fittags()
		self.tagspanel.setVisible(False)	# until a capture gives some
		notesrow = QHBoxLayout()
		# wide enough to type in, whatever the tags read take
		self.notesbox.setMinimumWidth(320)
		self.notesbox.setSizePolicy(QSizePolicy.Policy.Expanding,
			QSizePolicy.Policy.Expanding)
		notesrow.addWidget(self.notesbox, 1)
		notesrow.addWidget(self.tagspanel, 0)
		layout.addRow(QLabel("Notes"), notesrow)
		layout.addRow(QLabel("Tags"), self.tagsbox)

		fset = []
		if t and t.has is not None and len(t.has) > 0:
			fset = t.has
		self.featuresGroup = CheckBoxGroup(rb.featureNames(), fset)

		self.formGroupBox.setLayout(layout)
		self.errors = QLabel("")
		self.buttonBox = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
										  QDialogButtonBox.StandardButton.Cancel)
		mainLayout = QVBoxLayout()
		x = QWidget()
		lay2 = QHBoxLayout()
		lay2.addWidget(self.formGroupBox)
		feats = QVBoxLayout()
		feats.addWidget(self.featuresGroup)
		autobtn = QPushButton("AutoFeatures")
		autobtn.setToolTip("Check the features whose name or aka names are in the notes above, "
			"as AutoFeatures does for the trades listed. Features for other setups are not checked.")
		autobtn.clicked.connect(self.autofeatures)
		feats.addWidget(autobtn)
		lay2.addLayout(feats)
		# a new trade shows its capture at the right, once it has one
		self.capture = None
		if self.isnew:
			self.capture = CaptureView()
			self.capture.hint = self.formGroupBox.sizeHint()
			self.capture.setSizePolicy(QSizePolicy.Policy.Expanding,
				QSizePolicy.Policy.Expanding)
			self.capture.setVisible(False)
			lay2.addWidget(self.capture, 1)
		x.setLayout(lay2)
		mainLayout.addWidget(x)
		mainLayout.addWidget(self.errors)
		mainLayout.addWidget(self.buttonBox)
		self.setLayout(mainLayout)
		self.buttonBox.accepted.connect(self.accept)
		self.buttonBox.rejected.connect(self.reject)
		self.setAcceptDrops(True)
		if filepath is not None:
			if type(filepath) is not list:
				filepath = [filepath]
			self.adddropped(filepath)
	def dragEnterEvent(self, event):
		try:
			if event.mimeData().hasUrls():
				self.grafbox.setPlaceholderText("Drop your PNGs here")
				event.acceptProposedAction()
			else:
				event.ignore()
		except Exception:
			event.acceptProposedAction()

	def ocrscore(self, o):
		"""how much trade data the OCR found; a known instrument counts most"""
		if o is None:
			return -1
		score = 0
		if o.instr and self.rb.findInstrument(o.instr) is not None:
			score += 3
		for v in (o.ptstp, o.ptsstop, o.success, o.size, o.tin):
			if v is not None:
				score += 1
		return score

	def ocrbest(self, paths, read):
		"""the trade data in the charts at paths, read[path] being the text
		read in each ([(box, text, confidence)...]): paths with the one with
		most data first, and its data (a TradeOCR, or None)"""
		pats = [(i.instrument, rx) for i, rx in self.rb.instrumentpatterns()]
		best, bestscore, bestocr = 0, -1, None
		for i, p in enumerate(paths):
			o = TradeOCR.OCR(p, self.rb.setupNames(), pats, read.get(p) or [])
			if o is not None and o.texts:
				self.ocrtexts += o.texts
			score = self.ocrscore(o)
			if score > bestscore:
				best, bestscore, bestocr = i, score, o
		return [paths[best]] + paths[:best] + paths[best+1:], bestocr

	def readcharts(self, paths):
		"""read the charts at paths with OCR, in its process; chartsread
		fills in the form when they are all read"""
		self.stopocr()
		read = {}
		w = self.ocrworker = ocrworker.OCRWorker("", [(p, p) for p in paths], self)
		w.read.connect(lambda name, raw, boxes: read.__setitem__(name,
			[(tuple(b), t, c) for (t, c), b in zip(raw, boxes)]))
		w.failed.connect(lambda name, why: print(f"OCR of {name}: {why}", file=sys.stderr))
		w.finished.connect(lambda: self.chartsread(paths, read))
		self.errors.setText("Reading the charts…")
		self.reading = Busy(self)
		w.start()

	def chartsread(self, paths, read):
		"""the charts at paths were read (read, as for ocrbest): the one with
		most trade data goes first and fills in what is empty"""
		self.ocrworker = None
		self.reading.done()
		self.errors.setText("")
		order, self.tOCR = self.ocrbest(paths, read)
		grafs = self.grafs()
		if all(p in grafs for p in paths):	# not changed meanwhile
			rest = [g for g in grafs if g not in paths]
			self.grafbox.setText(";".join(map(showpath, order + rest)))
		if self.tOCR is not None:
			self.pnginfo()
			self.showcapture(order[0], self.tOCR.area)
		self.filltags()

	def stopocr(self):
		if self.ocrworker is not None:
			self.ocrworker.stop()
			self.ocrworker = None
			self.reading.done()

	def done(self, r):
		self.stopocr()
		super().done(r)

	def grafs(self):
		return [g for g in getstr(self.grafbox.text()).split(';') if g.strip()]

	def adddropped(self, paths):
		"""add dropped images to the trade; when it had none yet,
		the one with most data recognised is the primary one and fills the form"""
		paths = [p for p in paths if p]
		old = self.grafs()
		paths = [p for p in paths if p not in old]
		if not paths:
			return
		self.dropped.update(paths)
		self.grafbox.setText(';'.join(map(showpath, old + paths)))
		if not old:	# the first ones: read, to fill in the form
			self.showcapture(paths[0])
			self.readcharts(paths)

	def showcapture(self, path, area=None):
		"""show the capture at path at the right of the form, on area
		(x0, y0, x1, y1) of it when given (see graphocr.tradearea)"""
		v = self.capture
		if v is None:
			return
		if v.path != path:
			v.setimage(path)
		if not v.isVisible():
			v.setVisible(True)
			if self.isVisible():	# opened empty: it grows to make room
				self.resize(self.sizeHint().expandedTo(self.size()))
		if area is not None:
			v.showtrade(area)

	def pnginfo(self):
		if self.tOCR is None:
			return
		if self.tOCR.setup and len(self.setupbox.lineEdit().text()) == 0:
			self.setupbox.setCurrentText(self.tOCR.setup)
			self.setupchanged(self.tOCR.setup)	# its features
		if self.tOCR.type in self.types:	# BACKTEST in the chart
			self.typebox.setCurrentIndex(self.typebox.findData(self.tOCR.type))
		if self.tOCR.instr and len(self.instrbox.lineEdit().text()) == 0:
			self.instrbox.setCurrentText(self.rb.instrumentname(self.tOCR.instr))

		if self.tOCR.ptstp and len(self.tpbox.text()) == 0:
			self.tpbox.setText(f"{self.tOCR.ptstp}")
		if self.tOCR.ptsstop and len(self.stopbox.text()) == 0:
			self.stopbox.setText(f"{self.tOCR.ptsstop}")
		if self.tOCR.long is not None:
			if self.tOCR.long:
				self.dirbox.setCurrentText("Long")
			else:
				self.dirbox.setCurrentText("Short")
		if self.tOCR.success and self.tOCR.ptstp is not None:
			self.outbox.setText(f"{self.tOCR.ptstp}")
		elif self.tOCR.ptsstop is not None:
			self.outbox.setText(f"-{self.tOCR.ptsstop}")	# not "-None" when the stop was not read
		if self.tOCR.size is not None:
			self.sizebox.setText(f"{self.tOCR.size}")
		if self.tOCR.at is not None:
			qt = QDate(self.tOCR.at.year, self.tOCR.at.month, self.tOCR.at.day)
			self.datebox.setDate(qt)
		if self.tOCR.tin is not None:
			self.timeinbox.setTime(self.tOCR.tin)
		if self.tOCR.tout is not None:
			self.timeoutbox.setTime(self.tOCR.tout)

	def dropEvent(self, event):
		if event.mimeData().hasUrls():
			try:
				event.acceptProposedAction()
				self.adddropped([x.toLocalFile() for x in event.mimeData().urls()])
			except Exception as e:
				print(e, file=sys.stderr)
				event.acceptProposedAction()
		else:
			event.ignore()

	def filltags(self):
		"""suggest as tags the words read from the captures that look like
		features of the setup, keeping the ones picked"""
		was = set(self.checkedtags().values())
		self.tagslist.blockSignals(True)
		self.tagslist.clear()
		for tag, feat, words in self.rb.ocrtags(self.ocrtexts, self.setupbox.currentText()):
			it = QListWidgetItem(tag)
			it.setData(Qt.ItemDataRole.UserRole, feat)
			others = [w for w in words if w != tag]
			it.setToolTip(f"looks like the feature {feat}" + (f"; also read as {', '.join(others)}" if others else ""))
			self.tagslist.addItem(it)
			it.setSelected(feat in was)
		self.tagslist.blockSignals(False)
		self.fittags()
		self.tagspanel.setVisible(self.tagslist.count() > 0)

	def fittags(self):
		"""make the tags read list as wide as its longest tag, or a
		typical one if wider"""
		fm = self.tagslist.fontMetrics()
		w = max((fm.horizontalAdvance(self.tagslist.item(i).text())
			for i in range(self.tagslist.count())), default=0)
		w = max(w, self.tagsw, fm.horizontalAdvance("Tags read"))
		extra = 2*self.tagslist.frameWidth() + 24	# margins + scroll bar
		extra += self.tagslist.verticalScrollBar().sizeHint().width()
		self.tagslist.setFixedWidth(w + extra)

	def checkedtags(self):
		"""tag -> feature for the tags picked"""
		return {it.text(): it.data(Qt.ItemDataRole.UserRole) for it in self.tagslist.selectedItems()}

	def tagschecked(self):
		n = len(self.checkedtags())
		self.errors.setText(f"AutoFeatures will consider {n} tag{'s' if n != 1 else ''} too" if n else "")

	def autofeatures(self):
		"""check the features named in the notes of the form, and those of
		the tags checked"""
		found = self.rb.featuresin(self.notesbox.toPlainText(), self.setupbox.currentText())
		found |= set(self.checkedtags().values())
		checked = set(self.featuresGroup.checked_items())
		new = found - checked
		if new:
			items = [self.featuresGroup.model.item(r).text() for r in range(self.featuresGroup.model.rowCount())]
			self.featuresGroup.set_items(items, checked | new)
			self.errors.setText("AutoFeatures checked " + ", ".join(sorted(new)))
		else:
			self.errors.setText("AutoFeatures: no new features in the notes or the tags checked")

	def setupchanged(self, txt):
		if self.lastsetup == txt or self.rb is None:
			return
		nfset = self.rb.featureNames(txt)
		self.featuresGroup.set_items(nfset)
		self.lastsetup = txt
		self.filltags()	# features of this setup

	def edited(self):
		self.errors.setText("")
		t = Trade()
		if self.t:
			t.trade = self.t.trade
		t.instrument = getstr(self.instrbox.lineEdit().text())
		if t.instrument:
			t.instrument = self.rb.instrumentname(t.instrument)
		t.setup = getstr(self.setupbox.lineEdit().text())
		t.datein = self.datebox.date().toPython()
		t.timein = self.timeinbox.time().toPython()
		t.timeout = self.timeoutbox.time().toPython()
		ds = getstr(self.dirbox.currentText())
		t.dir = Dir.Long if ds == "Long" else Dir.Short
		t.type = self.typebox.currentData() or "D"
		t.lots = nborzero(self.sizebox.text())
		ptsin = nborzero(self.ptsinbox.text())
		ptsout = nborzero(self.ptsoutbox.text())
		ptsstop = nborzero(self.ptsstopbox.text())
		t.euros = nborzero(self.eurosbox.text())
		t.tp = nborzero(self.tpbox.text())
		t.stop = nborzero(self.stopbox.text())
		t.out = nborzero(self.outbox.text())
		if ptsin != 0 and ptsout != 0:
			if t.dir == Dir.Long:
				t.out = ptsout - ptsin
				if ptsstop != 0 and ptsstop > ptsin:
					self.errors.setText("bad stop for long")
					return None
				if ptsout < ptsin:	# a loss: its TP stays the one it had (the target missed)
					t.stop = ptsin-ptsout
				else:
					t.tp = ptsout - ptsin
					if ptsstop != 0:
						t.stop = ptsin - ptsstop
			else:
				t.out = ptsin - ptsout
				if ptsstop != 0 and ptsstop < ptsin:
					self.errors.setText("bad stop for short")
					return None
				if ptsout > ptsin:	# a loss: its TP stays the one it had
					t.stop = ptsout - ptsin
				else:
					t.tp = ptsin - ptsout
					if ptsstop != 0:
						t.stop = ptsstop - ptsin
		o = self.t
		if ptsin != 0 and ptsout != 0:	# its prices, given
			d = 1 if t.dir == Dir.Long else -1
			t.pricein, t.priceout = ptsin, ptsout
			t.pricestop = ptsstop if ptsstop != 0 else None
			t.pricetp = ptsin + d * t.tp if t.tp else None
		elif o is not None and (o.datein, o.timein, o.timeout, o.dir, o.tp, o.stop, o.out) == \
				(t.datein, t.timein, t.timeout, t.dir, t.tp, t.stop, t.out):	# still right
			t.pricein, t.pricestop, t.pricetp, t.priceout = o.pricein, o.pricestop, o.pricetp, o.priceout
		t.graf = self.grafs()
		t.notes = getstr(self.notesbox.toPlainText())
		t.has = set(self.featuresGroup.checked_items())
		t.tags = {x.strip().lstrip("#") for x in self.tagsbox.text().replace(",", ";").split(";") if x.strip().lstrip("#")}
		t.inval()
		e = t.checkOut()
		if t.lots == 0:
			t.lots = 1
		if t.euros == 0:
			t.rb = self.rb	# for its instrument's money per point
			t.euros = t.eurosfor()
		if e:
			self.errors.setText(e)
			return None
		try:
			if self.t is not None:
				self.t.copy_from(t)
				t = self.t
			if t.rb is None:
				t.rb = self.rb
			captures = self.copygraphs(t) if t.graf else []
			self.rb.defaultsfortrade(t)
			self.rb.dirty = True
			self.changed.emit()
			if captures or addedtrades.find(self.rb.trades, t.trade) is None or \
					addedtrades.find(addedtrades.pending(self.rb), t.trade) is not None:
				addedtrades.note(self.rb, t, captures)
		except Exception as e:
			print(f"failed to add: {e}", file=sys.stderr)
		return t


	def accept(self):
		t = self.edited()
		if t is None:
			return
		super(TradeEdit, self).accept()

	def copygraphs(self, t):
		"""copy the graphs of t into the roadbook; returns the files dropped
		that may go to the Trash once the trade is saved, each with its copy
		(see addedtrades)"""
		before = list(t.graf)
		for e in self.rb.storegraphs(t):
			print(e, file=sys.stderr)
		if not trashdropped():
			return []
		# storegraphs keeps the order
		return [(src, dst) for src, dst in zip(before, t.graf) if src in self.dropped and src != dst]
