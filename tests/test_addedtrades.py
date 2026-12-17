#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_addedtrades.py
# The list of trades added (addedtrades.py): captures stay where they were
# until the trade is known to be on disk, and a trade the roadbook loses,
# or a crash leaves unsaved, is noticed and put back.
#
import os
import sys
import tempfile
from datetime import date, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and bool(c)

D = tempfile.mkdtemp()
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
app = QApplication(sys.argv)

import addedtrades
import datawin
import imgwin
import tradeform
from data import RoadBook

trashed = []
def faketrash(path):	# never the user's real Trash
	os.remove(path)
	trashed.append(path)
	return True
addedtrades.totrash = faketrash
tradeform.TradeEdit.readcharts = lambda self, paths: None	# no OCR

R = os.path.join(D, "rb")
RoadBook.mknew(R)
LIST = os.path.join(R, addedtrades.ADDEDFILE)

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
datawin.QMessageBox.warning = staticmethod(lambda parent, title, text, *_: said.append(text))
answer = "Put Them Back"	# the button pressed when trades are missing
def fakeexec(box):
	said.append(box.text())
	box.pressed_ = next((b for b in box.buttons() if b.text() == answer), None)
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
	rb = RoadBook()
	rb.load(R)
	return [t.trade for t in rb.trades]

w = opened()
first = len(w.rb.trades)
check(not os.path.exists(LIST) and said == [], "nothing added: no list, nothing said")

# added, then saved
shot = capture("one.png")
w.tradestbl.add_row([shot])
n1 = w.rb.trades[-1].trade
check(len(w.rb.trades) == first + 1 and os.path.exists(shot) and [a.trade for a in addedtrades.pending(w.rb)] == [n1],
	"added: in the list, its capture still where it was")
w.saveroadbook()
check(n1 in ondisk() and trashed == [shot] and not os.path.exists(LIST) and said == [], "saved: the capture in the Trash, the list gone")
check(os.path.exists(w.rb.trades[-1].graf[0]), "and its copy in the roadbook")

# the roadbook loses it (as with the filtered list)
shot = capture("two.png")
w.tradestbl.add_row([shot])
n2 = w.rb.trades.pop().trade
check(not w.rb.dirty, "a trade lost: the roadbook sees no change")
check(w.offerlost() and n2 in [t.trade for t in w.rb.trades] and w.rb.dirty and f"trade {n2}" in said.pop(),
	"asked about it when leaving, and put back, unsaved")
w.saveroadbook()
check(n2 in ondisk() and not os.path.exists(shot) and not os.path.exists(LIST), "saved then")

# forgotten, or cancelled
shot = capture("three.png")
w.tradestbl.add_row([shot])
lost = w.rb.trades.pop()
answer = "Cancel"
check(not w.mayleave("Quit") and os.path.exists(LIST), "cancelled: RoadBook stays open, the trade still in the list")
answer = "Forget Them"
check(w.mayleave("Quit") and os.path.exists(shot) and not os.path.exists(LIST) and lost.trade not in ondisk(),
	"forgotten: its capture where it was")
said.clear()

# left unsaved on purpose: the capture stays
w.tradestbl.add_row([shot])
imgwin.asksave = lambda *_, **k: QMessageBox.StandardButton.Discard
check(w.mayleave("Quit") and os.path.exists(shot) and not os.path.exists(LIST), "quit without saving: the capture stays, the list goes")

# a crash before saving
w = opened()
w.tradestbl.add_row([shot])
n4 = w.rb.trades[-1].trade
answer = "Put Them Back"
w = opened()
check(n4 not in ondisk() and n4 in [t.trade for t in w.rb.trades] and w.rb.dirty, "after a crash, the next start puts it back")
t = addedtrades.find(w.rb.trades, n4)
check((t.instrument, t.datein, t.timein, t.lots, t.out) == ("NASDAQ", date(2026, 12, 17), time(9, 0), 2, 40)
	and t.graf and os.path.exists(t.graf[0]), "as it was, with its capture")
said.clear()

# deleted by the user: not missing
w.tradestbl.selectobj(t)
w.tradestbl.delete_row()
check(not os.path.exists(LIST) and w.offerlost() and said == [] and os.path.exists(shot), "one deleted is not missed")

# a bad copy in the roadbook: the capture is not trashed
w.tradestbl.add_row([shot])
with open(w.rb.trades[-1].graf[0], "wb") as f:
	f.write(b"broken")
w.saveroadbook()
check(os.path.exists(shot) and said and "no good copy" in said.pop(), "with a bad copy, the capture stays and it is said")

# captures dropped on a trade already saved
shot = capture("five.png")
form = tradeform.TradeEdit(w.rb, w.rb.trades[0], [shot])
form.accept()
check(os.path.exists(shot), "a capture added to an old trade stays until saved")
w.rb.dirty = True
w.saveroadbook()
check(not os.path.exists(shot) and not os.path.exists(LIST), "and then goes")

print("ALL OK" if ok else "FAILED", flush=True)
os._exit(0 if ok else 1)	# as the app ends: PySide's clean up at exit can hang
