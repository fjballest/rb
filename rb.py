

import os
import sys
from datawin import DataWindow
from menus import recentrbs
from data import RoadBook, tradedirs
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QLoggingCategory, QSettings, QStandardPaths
#
# roadbook using qt & python; take 2
#

def dirrbs(d):
	rbs = []
	try:
		for f in os.listdir(d):
			p = os.path.join(d, f)
			if RoadBook.isRoadBook(p):
				rbs += [p]
		return rbs
	except Exception as e:
		print(e)
		return []

def locaterbs():
	dirs = []
	rbs = []
	e = os.getenv('RBDIR')
	if e is not None:
		dirs += [e]
	else:
		dirs += tradedirs()	# /u/trade, ~/u/trade or the documents' trade
	dirs += QStandardPaths.standardLocations(QStandardPaths.StandardLocation.HomeLocation)
	dirs += QStandardPaths.standardLocations(QStandardPaths.StandardLocation.DocumentsLocation)
	for dir in dict.fromkeys(dirs):	# each one once
		rbs += dirrbs(dir)
	return rbs

if __name__ == "__main__":


	QLoggingCategory.setFilterRules(".")
	app = QApplication(sys.argv)
	rbs = locaterbs()
	win = DataWindow(app, rbs)
	win.show()
	import opswin
	# the one asked for (DayJournal can ask), else the last roadbook used,
	# else one found on disk, preferably named rb
	p = None
	if opswin.RBFLAG in sys.argv[1:-1]:
		p = sys.argv[sys.argv.index(opswin.RBFLAG) + 1]
		p = p if RoadBook.isRoadBook(p) else None
	if p is None:
		p = next((x for x in recentrbs() if RoadBook.isRoadBook(x)), None)
	if p is None and len(rbs) > 0:
		for rb in rbs:
			if os.path.basename(rb) == 'rb':
				p = rb
				break
		if p is None:
			p = rbs[0]
	if p is not None:
		rb = RoadBook()
		rb.load(p)
		win.changedata(rb)
	win.opsserver = opswin.serve(win)	# lists of trades sent by DayJournal
	if opswin.FLAG in sys.argv[1:-1]:	# or given to start with (DayJournal starts it so)
		path = sys.argv[sys.argv.index(opswin.FLAG) + 1]
		from PySide6.QtCore import QTimer
		QTimer.singleShot(0, lambda: opswin.opened(win, path))
	if opswin.IMPORTFLAG in sys.argv[1:-1]:	# the trades DayJournal picked, to add
		path = sys.argv[sys.argv.index(opswin.IMPORTFLAG) + 1]
		from PySide6.QtCore import QTimer
		QTimer.singleShot(0, lambda: opswin.importfile(win, path))
	code = app.exec()
	# end at once (os._exit), with what is kept written: PySide's own clean
	# up at exit deletes again widgets Qt had already deleted with their
	# windows, and crashed on macOS when quitting
	QSettings().sync()
	from menus import settings
	from drawbar import fibsettings
	settings().sync()
	fibsettings().sync()
	sys.stdout.flush()
	sys.stderr.flush()
	os._exit(code)
