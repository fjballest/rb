#
# RoadBook's settings, the same for every roadbook: one plain text file,
# ~/lib/roadbook, easy to read and edit by hand. A [name] line starts a
# section; each line after it is "key = value". Lines starting with #
# and blank lines are ignored; the first = splits the key from the
# value, and spaces around both are dropped. The sections:
#
#	settings	toolbar style, trade types hidden, DayJournal folder...
#	recent		the roadbooks opened last, newest first
#	columns		the columns of each table (table = order, -hidden)
#	filters		the filters saved with a name (name = expression)
#	tradetypes	the trade types (letter = name)
#	stats		the order and expansion of the statistics
#
# Older versions kept them in files in a folder ~/lib/roadbook; the
# first time, those are read into the file and the folder is removed
# (see convert).
#
import os
import shutil
import sys

from util import appconf

# the comment written after each section's [name] line
HEADERS = {
	"settings": "RoadBook's own settings",
	"recent": "the roadbooks opened last, newest first",
	"columns": "the columns of RoadBook's tables, in order; - marks those hidden",
	"filters": "RoadBook's saved filters: name = expression (use as @name)",
	"tradetypes": "trade types: letter = name (the name works as a tag in filters)",
	"stats": "the statistics window: the order of groups and statistics, "
		"those hidden, zoom",
}

TITLE = "RoadBook's settings: [section] lines, then key = value lines"

# the files of the old folder ~/lib/roadbook kept as name = value lines
OLDFILES = ("columns", "filters", "tradetypes", "stats")

def path():
	"""the path of RoadBook's settings file"""
	return appconf.libpath("roadbook")

def complain(p, e):
	print(f"rb: {p}: {e}", file=sys.stderr)

def readold(dir) -> dict:
	"""the sections kept in the files of the old folder dir. Raises
	OSError"""
	secs = {}
	for name in OLDFILES:
		try:
			with open(os.path.join(dir, name), encoding="utf-8") as f:
				secs[name] = appconf.parsesections(f)[""]
		except FileNotFoundError:
			pass
	ini = os.path.join(dir, "settings")
	if os.path.exists(ini):
		from PySide6.QtCore import QSettings
		s = QSettings(ini, QSettings.Format.IniFormat)
		recent = s.value("recent", [])
		if isinstance(recent, str):
			recent = [recent]
		secs["recent"] = {str(i + 1): r for i, r in enumerate(recent or []) if r}
		secs["settings"] = {k: str(s.value(k)) for k in s.allKeys() if k != "recent"}
	return secs

def holds(got: dict, secs: dict) -> bool:
	"""whether the sections read, got, have every entry of secs"""
	one = appconf.oneline
	for name, d in secs.items():
		g = got.get(name, {})
		for k, v in d.items():
			if g.get(one(str(k).replace("=", " "))) != one(v):
				return False
	return True

def convert():
	"""read the old folder ~/lib/roadbook into the settings file, once.
	The folder is moved aside to roadbook.old, the file written, and the
	folder removed only when the file holds all it had; if RoadBook stops
	half way, the next start goes on from where it was"""
	p = path()
	old = p + ".old"
	try:
		if os.path.isdir(p):
			readold(p)	# readable, or leave it as it is
			os.rename(p, old)
		if not os.path.isdir(old):
			return
		secs = readold(old)
		if not os.path.exists(p):
			appconf.writesections(p, secs, TITLE, HEADERS)
		if not holds(appconf.readsections(p), secs):
			complain(p, f"does not hold all of {old}; that folder is kept")
			return
		shutil.rmtree(old)
	except OSError as e:
		complain(p, e)

def loadall() -> dict:
	"""all the sections of the settings file; {} if missing"""
	convert()
	try:
		return appconf.readsections(path())
	except OSError as e:
		complain(path(), e)
	return {}

def load(name) -> dict:
	"""the key = value lines of the section name, in order; {} if none"""
	return loadall().get(name, {})

def save(name, d: dict):
	"""make d the section name, keeping the others"""
	p = path()
	secs = loadall()
	secs[name] = dict(d)
	try:
		os.makedirs(os.path.dirname(p), exist_ok=True)
		appconf.writesections(p, secs, TITLE, HEADERS)
	except OSError as e:
		complain(p, e)

def get(name, key, default=None):
	return load(name).get(key, default)

def put(name, key, value):
	"""set one entry of the section name (remove it if value is None),
	keeping the others"""
	d = load(name)
	if value is None:
		d.pop(key, None)
	else:
		d[key] = value
	save(name, d)
