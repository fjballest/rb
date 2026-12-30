#
# How paths are shown: /u/... rather than $HOME/u/... when both are the
# same place (a symbolic link), so they are shorter; and places compared
# with symbolic links resolved. Every path shown to the user goes through
# showpath. Folders whose names match the patterns of a setting are left
# out of the Open Recent lists (isignored), and so are temporary
# folders (istemp). The same file is in RoadBook
# and DayJournal.
#
import fnmatch
import os
import tempfile

TEMPDIRS = ("/tmp", "/var/tmp", "/var/folders")	# where temporary directories are made (/var/folders: macOS)

def showpath(p):
	"""p as shown (and kept in recent lists): a full path, and /u/... rather
	than $HOME/u/... when both are the same place. Empty stays empty."""
	if not p:
		return p
	p = os.path.abspath(os.path.expanduser(p))
	hu = os.path.join(os.path.expanduser("~"), "u")
	if p == hu or p.startswith(hu + os.sep):
		alt = "/u" + p[len(hu):]
		try:
			if os.path.samefile(alt, p):
				return alt
		except OSError:
			pass
	return p

def istemp(p):
	"""whether p is in a temporary directory (a test's, a practice
	journal's or roadbook's), never a recent one to open"""
	real = os.path.realpath(p)
	tmps = {os.path.realpath(t) for t in TEMPDIRS + (tempfile.gettempdir(),)}
	return any(real == t or real.startswith(t.rstrip(os.sep) + os.sep) for t in tmps)

def samepath(a, b):
	"""whether paths a and b are the same place, symbolic links resolved"""
	return os.path.realpath(a) == os.path.realpath(b)

def uniqpaths(paths):
	"""paths as shown (showpath), without those that are the same place as
	one before them (through symbolic links)"""
	seen = set()
	out = []
	for p in paths:
		p = showpath(p)
		k = os.path.realpath(p)
		if k not in seen:
			seen.add(k)
			out.append(p)
	return out

# names of folders left out of Open Recent unless set otherwise: backups,
# temporary ones and copies kept before a big change (as DayJournalNQ.backup,
# rb.BCK, rb-before-recovery-261217, DayJournalNQ.candles-2026-12-18)
IGNOREDEFAULT = ("*back*, *bak*, *bck*, *tmp*, *temp*, *before*, *dump*, *copy*, *.old, *-old, "
	"*[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*")

def ignorepatterns(text):
	"""the patterns of text, separated by commas (empty ones dropped)"""
	return [t.strip() for t in (text or "").split(",") if t.strip()]

def isignored(p, patterns):
	"""whether the name of folder p matches one of the shell patterns
	(* ? [...]), case ignored"""
	name = os.path.basename(os.path.normpath(p)).casefold()
	return any(fnmatch.fnmatchcase(name, t.casefold()) for t in patterns)
