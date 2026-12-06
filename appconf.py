#
# Where the programs keep their settings and data of their own: plain
# text files in ~/lib, visible and easy to read and edit, rather than in
# Qt's native place (a binary plist in ~/Library/Preferences on macOS,
# the registry on Windows) or dot files.
#
#	~/lib/roadbook/settings		RoadBook's settings
#	~/lib/dayjournal/settings	DayJournal's settings
#	~/lib/dayjournal/news.txt	the news dates fetched
#	~/lib/dayjournal/indicators/	the Pine indicators imported
#	~/lib/drawing			the drawing tools' levels, for both
#
# A settings file has a name = value line per setting (QSettings'
# ini format; settings with a / in their name go under [section] lines).
# The first time one is used, what Qt kept in its native place for the
# program is copied into it, so nothing is lost. The same file is in
# RoadBook and DayJournal.
#
import os
import shutil

from PySide6.QtCore import QSettings

LIBDIR = os.path.join(os.path.expanduser("~"), "lib")
_moved = set()	# the files already looked at for their old settings

def libpath(*names):
	"""the path of names in ~/lib (LIBDIR)"""
	return os.path.join(LIBDIR, *names)

def settings(path, org, app):
	"""the settings kept in the text file path, which takes the native
	ones of org/app the first time"""
	s = QSettings(path, QSettings.Format.IniFormat)
	if path in _moved:
		return s
	_moved.add(path)
	if os.path.exists(path):
		return s
	try:
		os.makedirs(os.path.dirname(path), exist_ok=True)
	except OSError:
		return s
	old = QSettings(org, app)
	old.setFallbacksEnabled(False)	# not the system's own (macOS global domain)
	for k in old.allKeys():
		s.setValue(k, old.value(k))
	s.sync()
	return s

def rbsettings():
	"""RoadBook's settings"""
	return settings(libpath("roadbook", "settings"), "pylg", "RoadBook")

def djsettings():
	"""DayJournal's settings"""
	return settings(libpath("dayjournal", "settings"), "pyjou", "DayJournal")

def drawsettings():
	"""the drawing tools' settings, the same for every program using them"""
	return settings(libpath("drawing"), "fjballest", "drawing")

def datadir(name, old=None):
	"""the folder ~/lib/name, where a program keeps data of its own; what
	is in folder old (where it was kept before) and not in it yet is
	moved into it"""
	d = libpath(name)
	os.makedirs(d, exist_ok=True)
	try:
		left = os.listdir(old) if old and os.path.isdir(old) else []
	except OSError:
		left = []
	for n in left:
		if not os.path.exists(os.path.join(d, n)):
			try:
				shutil.move(os.path.join(old, n), os.path.join(d, n))
			except OSError:
				pass
	return d
