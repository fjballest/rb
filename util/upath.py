#
# How paths are shown: /u/... rather than $HOME/u/... when both are the
# same place (a symbolic link), so they are shorter; and places compared
# with symbolic links resolved. Every path shown to the user goes through
# showpath. The same file is in RoadBook and DayJournal.
#
import os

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
