#
# Where the programs keep their settings and data of their own: plain
# text files in ~/lib, visible and easy to read and edit, rather than in
# Qt's native place (a binary plist in ~/Library/Preferences on macOS,
# the registry on Windows) or dot files.
#
#	~/lib/roadbook			RoadBook's settings (a section file)
#	~/lib/dayjournal/settings	DayJournal's settings
#	~/lib/dayjournal/news.txt	the news dates fetched
#	~/lib/dayjournal/indicators/	the Pine indicators imported
#	~/lib/drawing			the drawing tools' levels, for both
#
# A settings file has a name = value line per setting (QSettings'
# ini format; settings with a / in their name go under [section] lines).
# RoadBook's is a section file of its own, read and written by
# readsections and writesections: [name] lines, each followed by its
# key = value lines, kept as they are (no quoting, one line each).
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

def parsesections(lines) -> dict:
	"""the sections of lines: name -> {key: value}, in order; # lines
	and blank ones are left out, the lines before the first [name] go to
	section "" """
	secs = {}
	d = secs.setdefault("", {})
	for ln in lines:
		ln = ln.strip()
		if not ln or ln.startswith("#"):
			continue
		if ln.startswith("[") and ln.endswith("]") and "=" not in ln:
			d = secs.setdefault(ln[1:-1].strip(), {})
		elif "=" in ln:
			k, v = ln.split("=", 1)
			if k.strip():
				d[k.strip()] = v.strip()
	return secs

def readsections(path) -> dict:
	"""the sections of the file path; {} if missing. Raises OSError"""
	try:
		with open(path, encoding="utf-8") as f:
			return parsesections(f)
	except FileNotFoundError:
		return {}

def oneline(s) -> str:
	return " ".join(str(s).split())

def writesections(path, secs: dict, title="", headers=None):
	"""write secs (name -> {key: value}) as the file path, through a
	temporary file: title and headers[name] go as # comments. Raises
	OSError"""
	headers = headers or {}
	tmp = path + ".new"
	with open(tmp, "w", encoding="utf-8") as f:
		if title:
			f.write(f"# {title}\n")
		for name, d in secs.items():
			if not d or not name:
				continue
			f.write(f"\n[{name}]\n")
			if name in headers:
				f.write(f"# {headers[name]}\n")
			for k, v in d.items():
				f.write(f"{oneline(str(k).replace('=', ' '))} = {oneline(v)}\n")
	os.replace(tmp, path)

def rbrecent() -> list:
	"""the roadbooks RoadBook opened last, newest first: the [recent] of
	~/lib/roadbook, or the recent of its settings in the folder that
	older versions kept there"""
	p = libpath("roadbook")
	if os.path.isdir(p):
		v = QSettings(os.path.join(p, "settings"), QSettings.Format.IniFormat).value("recent", [])
		return [v] if isinstance(v, str) else list(v or [])
	try:
		return list(readsections(p).get("recent", {}).values())
	except OSError:
		return []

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
