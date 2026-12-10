#
# headless tests of files macOS asks RoadBook to open (Open With, the
# Dock, the Share menu): QT_QPA_PLATFORM=offscreen python3 tests/test_fileopen.py
#
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["HOME"] = tempfile.mkdtemp()

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and bool(c)

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtGui import QColor, QFileOpenEvent, QImage
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from data import RoadBook
from util import appconf
from util.fileopen import Opener

def wait(ms):
	loop = QEventLoop()
	QTimer.singleShot(ms, loop.quit)
	loop.exec()

D = tempfile.mkdtemp()
appconf.LIBDIR = D
shots = []
for n in ("a.png", "b.jpg"):
	img = QImage(400, 200, QImage.Format.Format_RGB32)
	img.fill(QColor(240, 240, 230))
	shots.append(os.path.join(D, n))
	img.save(shots[-1])
other = os.path.join(D, "notes.txt")
open(other, "w").write("x")

# the opener gathers the files of one request
got = []
Opener(app, got.append)
for p in shots + [shots[0], "/no/such/file.png"]:
	QCoreApplication.sendEvent(app, QFileOpenEvent(p))
check(got == [], "nothing handed over at once")
wait(500)
check(got == [shots], "the files of a request handed over together, once each")

# images opened start a new trade with them
from datawin import DataWindow
R = os.path.join(D, "rb")
RoadBook.mknew(R)
rb = RoadBook()
rb.load(R)
w = DataWindow(app, [R])
w.changedata(rb)
w.show()
asked = []
w.tradestbl.add_row = lambda paths=None: asked.append(paths)
w.openedfiles(shots + [other])
check(asked == [shots], "images opened start a new trade with them as graphs")
w.openedfiles([other])
check(len(asked) == 1, "other files are left alone")
# a click on the Dock icon (the app made active) brings the window back
w.showMinimized()
wait(50)
w.reopened()
wait(50)
check(w.isVisible() and not w.isMinimized(), "the window minimized comes back when none is shown")
w.reopened()
check(w.isVisible(), "and stays when shown")
sys.exit(0 if ok else 1)
