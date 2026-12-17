#
# For the tests that add trades: a user who fills in the trade form and
# answers the dialogs, a Trash that is not the real one, and a roadbook in
# the folder FAKEUSERDIR, or a temporary one.
#
import os
import sys
import tempfile
from datetime import date, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
D = os.environ.get("FAKEUSERDIR") or tempfile.mkdtemp()
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")
from PySide6.QtWidgets import QApplication, QDialog
app = QApplication(sys.argv)

import addedtrades
import datawin
import tradeform
from data import RoadBook

R = os.path.join(D, "rb")
TRASH = os.path.join(D, "trash")
LIST = os.path.join(R, addedtrades.ADDEDFILE)
os.makedirs(TRASH, exist_ok=True)
if not RoadBook.isRoadBook(R):
	RoadBook.mknew(R)

trashed = []
def faketrash(path):
	os.rename(path, os.path.join(TRASH, os.path.basename(path)))
	trashed.append(path)
	return True
addedtrades.totrash = faketrash
tradeform.TradeEdit.readcharts = lambda self, paths: None	# no OCR

def capture(name):
	p = os.path.join(D, name)
	with open(p, "wb") as f:
		f.write(b"capture " + name.encode())
	return p

def fill(form):
	"""the form filled in and accepted"""
	form.instrbox.setCurrentText("NASDAQ")
	form.setupbox.setCurrentText("ICT")
	form.datebox.setDate(date(2026, 12, 17))
	form.timeinbox.setTime(time(9, 0))
	form.timeoutbox.setTime(time(9, 30))
	for box, v in ((form.tpbox, "40"), (form.stopbox, "20"), (form.outbox, "40"), (form.sizebox, "2")):
		box.setText(v)
	form.accept()
	return QDialog.DialogCode.Accepted if form.result() else QDialog.DialogCode.Rejected
tradeform.TradeEdit.exec = fill

said = []	# the messages shown
answers = {"lost": "Put Them Back"}	# the button pressed when trades are missing
datawin.QMessageBox.warning = staticmethod(lambda parent, title, text, *_: said.append(text))
def fakeexec(box):
	said.append(box.text())
	box.pressed_ = next((b for b in box.buttons() if b.text() == answers["lost"]), None)
datawin.QMessageBox.exec = fakeexec
datawin.QMessageBox.clickedButton = lambda box: box.pressed_

def opened():
	"""RoadBook started again: a window with the roadbook on disk"""
	rb = RoadBook()
	rb.load(R)
	w = datawin.DataWindow(app, [R])
	w.changedata(rb)
	for _ in range(5):
		app.processEvents()
	return w

def ondisk():
	"""the numbers of the trades in the roadbook on disk"""
	rb = RoadBook()
	rb.load(R)
	return [t.trade for t in rb.trades]
