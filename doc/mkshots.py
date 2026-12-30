#
# The screenshots of the README and the manual, taken again after the UI
# changes: a sample roadbook made up (no user data; sample.py, as the
# tutorials' practice roadbook), each window opened on it and grabbed. Run from the top of the repo:
#
#	QT_QPA_PLATFORM=offscreen python3 doc/mkshots.py [shot...]
#
# with no shots it takes them all; -l lists them. The same tool, the same
# way, is in DayJournal (pyjou doc/mkshots.py).
#
import os
import shutil
import sys
import tempfile
from datetime import date, timedelta

TOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, TOP)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
D = os.path.join(tempfile.gettempdir(), "trade")	# as the user's /u/trade, shown in the shots
shutil.rmtree(D, ignore_errors=True)
os.makedirs(D)
os.environ["HOME"] = D	# no recent roadbooks or settings of the user
from util import appconf
appconf.LIBDIR = os.path.join(D, "lib")

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)

import backup
import sample
import datawin
from data import RoadBook

START, END = date(2026, 1, 5), date(2026, 12, 24)

def mksample():
	"""the sample roadbook in D (sample.py), with a few backups"""
	r = sample.make(os.path.join(D, "rb"), START, END)
	for k in (9, 5, 2, 1):	# a few backups, one per day
		backup.makebackup(r, END - timedelta(k))
	return r

def settle(n=30):
	for _ in range(n):
		app.processEvents()

def grab(w, path, crop=None):
	settle()
	img = w.grab()
	if crop:
		img = img.copy(0, 0, *crop)
	img.save(os.path.join(TOP, path))
	print("mkshots:", path, img.width(), "x", img.height())

def mainwin(w, size=(1600, 940)):
	w.resize(*size)
	w.show()
	settle()
	return w

def trades(w, path, size, text=None, crop=None):
	"""the trades tab, with the last trade selected and the text filter"""
	mainwin(w, size)
	if text:
		w.quicktext.settext(text)
		w.setquickfilter(text)
	w.tradesdock.raise_()
	w.tradestbl.selectobj(w.rb.listedtrades()[-1])
	grab(w, path, crop)
	w.quicktext.settext("")
	w.setquickfilter("")

def calendar(w, path, size, tab):
	mainwin(w, size)
	w.calendar.parentWidget().raise_()
	w.calendar.showdate(END - timedelta(3))
	w.calendar.tabs.setCurrentIndex(tab)
	grab(w, path)
	w.calendar.tabs.setCurrentIndex(0)
	w.tradesdock.raise_()

def filterwin(w, path):
	w.filter()
	w.filterwindow.setexpr("fvg setup:[ICT2022, ICTFVG] !feature:Plumas")
	w.filterwindow.resize(1260, 260)
	grab(w.filterwindow, path)
	w.filterwindow.setexpr("")	# the other shots unfiltered
	w.filterwindow.close()

def stats(w, path):
	w.stats()
	w.statswindow.resize(1600, 940)
	grab(w.statswindow, path)
	w.statswindow.close()

def graphics(w, path):
	w.tradegraphics(w.rb.trades[-1])
	g = w.graphwindow
	g.resize(1600, 1000)
	settle()
	g.enable_fit_mode()
	grab(g, path)
	g.close()

def backups(w, path):
	dlg = backup.BackupDialog(w)
	dlg.show()
	grab(dlg, path)
	dlg.close()

# the capture of a trade imported is DayJournal's multi-TF view, taken by
# its doc/mkshots.py, in the clone next to this one
DJSHOT = os.path.join(TOP, "..", "pyjou", "doc", "img", "multitf.png")

def djcapture(w, path):
	if not os.path.exists(DJSHOT):
		print(f"mkshots: {path}: no {DJSHOT} (run doc/mkshots.py multitf in DayJournal)", file=sys.stderr)
		return
	shutil.copy(DJSHOT, os.path.join(TOP, path))
	print("mkshots:", path, "from DayJournal")

SHOTS = {	# name: (file, what takes it)
	"screen1": ("screenshots/screen1.png", lambda w, p: trades(w, p, (1600, 940), "fvg | ifvg")),
	"screen2": ("screenshots/screen2.png", lambda w, p: calendar(w, p, (1600, 940), 0)),
	"screen6": ("screenshots/screen6.png", lambda w, p: calendar(w, p, (1600, 940), 1)),
	"screen3": ("screenshots/screen3.png", filterwin),
	"screen4": ("screenshots/screen4.png", stats),
	"screen5": ("screenshots/screen5.png", graphics),
	"toolbar": ("doc/img/toolbar.png", lambda w, p: trades(w, p, (1400, 940), crop=(1400, 520))),
	"trades": ("doc/img/trades.png", lambda w, p: trades(w, p, (1500, 800))),
	"calendar": ("doc/img/calendar.png", lambda w, p: calendar(w, p, (1500, 800), 0)),
	"year": ("doc/img/year.png", lambda w, p: calendar(w, p, (1500, 800), 1)),
	"backups": ("doc/img/backups.png", backups),
	"import-ops": ("doc/img/import-ops.png", djcapture),
}

def main():
	names = sys.argv[1:] or list(SHOTS)
	if names == ["-l"]:
		for n, (p, _) in SHOTS.items():
			print(n, p)
		return
	bad = [n for n in names if n not in SHOTS]
	if bad:
		sys.exit(f"mkshots: no shot {', '.join(bad)} (-l lists them)")
	r = mksample()
	rb = RoadBook()
	rb.load(r)
	w = datawin.DataWindow(app, [r])
	w.changedata(rb)
	for n in names:
		p, fn = SHOTS[n]
		fn(w, p)
	shutil.rmtree(D, ignore_errors=True)

if __name__ == "__main__":
	main()
