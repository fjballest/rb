#
# headless tests of Help ▸ Tutorials: QT_QPA_PLATFORM=offscreen python3 tests/test_tutorial.py
# the lessons of doc/TUTORIAL.md read; every action, widget and check
# they name found in the window on the practice roadbook (those of the
# graphics window once it is open), so they can't go stale; the practice
# roadbook has its trades and charts, opens in the window and is never a
# recent roadbook; a lesson followed: a step waiting for an action ends
# when it is triggered, one waiting for a button of a window not shown
# yet when it is clicked, one waiting for a change when it changes
#
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and c

D = tempfile.mkdtemp()
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from data import RoadBook
from datawin import DataWindow
import menus
import practice
import sample
from util import tutor

def settle(n=20):
	for _ in range(n):
		app.processEvents()
		time.sleep(0.02)

# ---- the practice roadbook
practice.dir = os.path.join(D, practice.NAME)
p = practice.make()
rb = RoadBook()
rb.load(p)
check(len(rb.trades) > practice.WEEKS * 3, f"the practice roadbook has {len(rb.trades)} trades")
withcharts = [t for t in rb.trades if os.path.exists(rb.graphpaths(t)[0])]
check(len(withcharts) == sample.CHARTS and withcharts == rb.trades[-sample.CHARTS:], "the last ones with a chart")
check(len({t.type for t in rb.trades}) > 1 and any(t.euros for t in rb.trades), "of several types, with their euros")
check(practice.make() == p, "made once")
mine, practice.dir = practice.dir, None
check(menus.istemp(practice.where()), "it goes in the temporary directory by default")
practice.dir = mine

R = os.path.join(D, "rb")
RoadBook.mknew(R)
own = RoadBook()
own.load(R)
menus.saverecent([R])
dw = DataWindow(app, [R])
dw.changedata(own)
dw.resize(1400, 850)
dw.show()
settle()
check(not practice.isin(dw), "the window on one's own roadbook")
check(practice.show(dw) is dw and practice.isin(dw), "the practice roadbook opened in it")
check(menus.recentrbs() == [R], "and never kept as a recent one")

# ---- every lesson's names found
all = tutor.lessons()
check(len(all) >= 7, f"{len(all)} lessons")
check(sum(len(l.steps) for l in all) > 30, f"{sum(len(l.steps) for l in all)} steps")
bad = [b for l in all for b in tutor.problems(dw, l, menus.TUTORCHECKS)]
check(not bad, "what the lessons name is in the window" + "".join("\n\t" + b for b in bad))
for l in all:
	for s in l.steps:
		if s.do and not tutor.isother(s.do):
			check(tutor.hint(dw, s.do), f"{l.title} / {s.title}: where {s.do} is ({tutor.hint(dw, s.do)})")
		if s.point and not tutor.isother(s.point):
			check(tutor.widgetof(dw, s.point) is not None, f"{l.title} / {s.title}: {s.point} shown")

# ---- Help ▸ Tutorials
h = next(a.menu() for a in dw.menuBar().actions() if a.text().replace("&", "") == "Help")
sub = next(a.menu() for a in h.actions() if a.menu() is not None and "Tutorials" in a.text())
check([a.text() for a in sub.actions() if a.text()][:len(all)] == [l.title for l in all], "a menu entry per lesson")

# ---- the graphics window lesson followed
lesson = next(l for l in all if l.title == "The graphics window")
t = tutor.start(dw, lesson, menus.TUTORCHECKS, practice)
settle()
check(t.isVisible() and not t.practicebtn.isVisible(), "the lesson's intro, on the practice roadbook already")
t.next()
check(t.step().wait == ("change", "trade") and not t.done, "a step waiting for a trade picked")
dw.tradestbl.selectobj(next(x for x in dw.rb.trades if os.path.exists(dw.rb.graphpaths(x)[0])
	and x.trade == max(y.trade for y in dw.rb.trades)))
settle(15)
check(t.done, "done once one is")
t.go(1)	# Open its graphs
check("⌘G" in t.where.text() or "Ctrl+G" in t.where.text(), f"the step says where Graphics is: {t.where.text()}")
next(a for a in tutor.actions(dw, "Graphics") if a.menu() is None).trigger()
settle(15)
check(t.done and dw.graphwindow is not None and dw.graphwindow.isVisible(), "Graphics opens the window and ends the step")
for l in all:	# what the lessons name in it
	for s in l.steps:
		for name in (s.do, s.point):
			if name and name.startswith("ImageViewer."):
				check(tutor.widgetof(dw, name) is not None, f"{l.title} / {s.title}: {name} found")
t.go(2)	# Draw on it
from PySide6.QtCore import QPointF
from util.drawing import AddCmd, LineShape
v = dw.graphwindow.view
ln = LineShape(QPointF(100, 100), QPointF(400, 200), "#e53935", 2)
v.additem(ln)
v.undo.push(AddCmd(v.scene(), ln))
settle(15)
check(t.done, "a drawing made ends the step")
t.go(3)	# Save the drawing
check(t.slots, "a button of the graphics window waited for")
dw.graphwindow.save_button.click()
check(t.done, "and clicking it ends the step")
t.go(4)	# Other trades
before = t.base
dw.graphwindow.prev_button.click()
settle(15)
check(before is not None and t.done, "going to another trade ends the step")
t.close()
settle()

dw.graphwindow.close()
settle()
print("all ok" if ok else "FAILED")
sys.exit(0 if ok else 1)
