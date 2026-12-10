

#
# RoadBook: a trading journal (see README.md and doc/DESIGN.md)
#
#	python3 rb.py
#
# With --ocr it is the OCR process the window starts (util/ocrworker.py):
# nothing else is imported then, so torch loads without PySide's import
# hook. DayJournal talks to it on its socket (opswin.serve).
#
import os
import sys

def dirrbs(d):
	from data import RoadBook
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
	from data import tradedirs
	from PySide6.QtCore import QStandardPaths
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

OCRFLAG = "--ocr"	# as ocrworker.OCRFLAG, which imports Qt

def main():
	if OCRFLAG in sys.argv:	# the OCR process the window starts (util/ocrworker.py)
		from util import ocr
		ocr.serve()
		return
	from util import ocrworker
	ocrworker.SCRIPT = os.path.abspath(__file__)
	from PySide6.QtCore import QLoggingCategory
	from PySide6.QtWidgets import QApplication
	from data import RoadBook
	from datawin import DataWindow
	from menus import recentrbs
	QLoggingCategory.setFilterRules(".")
	app = QApplication(sys.argv)
	rbs = locaterbs()
	win = DataWindow(app, rbs)
	win.show()
	import opswin
	# the last roadbook used, else one found on disk, preferably named rb
	# (DayJournal asks for another one on the socket, see opswin.serve)
	p = next((x for x in recentrbs() if RoadBook.isRoadBook(x)), None)
	if p is None and len(rbs) > 0:
		p = next((x for x in rbs if os.path.basename(x) == "rb"), rbs[0])
	if p is not None:
		rb = RoadBook()
		rb.load(p)
		win.changedata(rb)
	win.opsserver = opswin.serve(win)	# requests of DayJournal
	from util.fileopen import Opener
	win.opener = Opener(app, win.openedfiles, win.reopened)	# Open With, the Dock, the Share menu
	code = app.exec()
	# end at once (os._exit), with what is kept written: PySide's own clean
	# up at exit deletes again widgets Qt had already deleted with their
	# windows, and crashed on macOS when quitting
	from menus import settings
	from util.drawbar import fibsettings
	settings().sync()
	fibsettings().sync()
	sys.stdout.flush()
	sys.stderr.flush()
	os._exit(code)

if __name__ == "__main__":
	main()
