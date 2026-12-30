#
# the practice roadbook of the tutorials (Help ▸ Tutorials, util/tutor.py):
# a sample roadbook (sample.py) with the trades of the last weeks, the last
# ones with a chart, in a temporary directory, so the lessons can be
# followed without touching a real roadbook. Being temporary, it is never
# a recent roadbook nor the one RoadBook starts with; it is made again
# once the system removes it.
#
import os
import tempfile
from datetime import date, timedelta

import sample
from data import RoadBook

LABEL = "Open the Practice Roadbook"
NAME = "rbpractice"
WEEKS = 6	# of trades, up to yesterday

dir = None	# where it is made: in the temporary directory by default

def where():
	return dir or os.path.join(tempfile.gettempdir(), NAME)

def make(today=None):
	"""the practice roadbook, made if there is none; its directory"""
	d = where()
	if RoadBook.isRoadBook(d):
		return d
	end = today or date.today()
	return sample.make(d, end - timedelta(weeks=WEEKS), end)

def isin(win):
	"""whether win (RoadBook's window) has the practice roadbook open"""
	rb = getattr(win, "rb", None)
	return rb is not None and rb.dir is not None and os.path.realpath(rb.dir) == os.path.realpath(where())

def show(win):
	"""the practice roadbook opened in win, RoadBook's window (it asks
	first about unsaved changes of the one open); win, or None if it stays"""
	win.openroadbook1(make())
	return win if isin(win) else None
