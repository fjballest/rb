#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_busy.py
# The busy cursor (util/busy.py): busy() puts the wait cursor back however
# its block ends, Busy keeps the busy cursor until done() (once, even if
# called again, or when its owner goes), and they nest. The apps set the
# cursor only through it, so none is left on by an error path.
#
import os
import re
import sys

top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, top)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QApplication

from util.busy import Busy, busy

def check(cond, what):
	if not cond:
		raise AssertionError(what)
	print("ok", what)

def shape():
	"""the cursor the app shows over all its windows, None if its own"""
	c = QApplication.overrideCursor()
	return c.shape() if c is not None else None

app = QApplication.instance() or QApplication(sys.argv)
WAIT, BUSY = Qt.CursorShape.WaitCursor, Qt.CursorShape.BusyCursor

with busy():
	check(shape() == WAIT, "busy(): the wait cursor while its block runs")
check(shape() is None, "and the app's own cursor after it")
try:
	with busy():
		raise OSError("no file")
except OSError:
	pass
check(shape() is None, "put back when the block fails too")

b = Busy()
check(shape() == BUSY, "Busy: the busy cursor while the work goes on")
with busy():
	check(shape() == WAIT, "the wait cursor over it")
check(shape() == BUSY, "the busy cursor again after it")
b.done()
check(shape() is None, "none once done")
with busy():
	b.done()
	check(shape() == WAIT, "done() again takes nothing else away")
check(shape() is None, "so all are put back")
with Busy() as b:
	check(shape() == BUSY, "with Busy(): busy in the block")
check(shape() is None and not b.on, "done after it")
owner = QObject()
Busy(owner)
owner.deleteLater()
del owner
from PySide6.QtCore import QCoreApplication, QEvent
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
check(shape() is None, "done when its owner goes away")

# the apps set the cursor only through util/busy.py
setter = re.compile(r"\b(setOverrideCursor|restoreOverrideCursor)\b")
bad = []
for d, _, files in os.walk(top):
	if os.sep + "." in d or "build" in d.split(os.sep):
		continue
	for f in files:
		p = os.path.join(d, f)
		if not f.endswith(".py") or p in (os.path.join(top, "util", "busy.py"), os.path.abspath(__file__)):
			continue
		with open(p, encoding="utf-8") as fd:
			bad += [f"{os.path.relpath(p, top)}:{i}" for i, l in enumerate(fd, 1) if setter.search(l)]
check(not bad, "the cursor set only by util/busy.py" + (": not in " + ", ".join(bad) if bad else ""))
print("ALL OK")
