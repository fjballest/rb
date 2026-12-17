#
# The trades added and not yet known to be saved: a list of its own, apart
# from the roadbook in memory, to notice any the roadbook loses. It is
# added.txt in the roadbook's folder: a copy of each trade as it was
# accepted, with the captures dropped on it. These take the name of their
# copy in the roadbook, in the folder they are in, to tell them from those
# not added yet. Once trades.csv, read again from the disk, has the trade
# and a copy of its captures, these go to the Trash and the trade leaves
# the list. If it is dropped instead, they get their names back.
# The file is there only while some trade is in it.
#
import os
import sys
from dataclasses import dataclass, field, fields
from typing import List, Optional

from csv_mapper import load_objects_from_csv, write_objects_to_csv
from data import RoadBook, Trade, safecopy, totrash

ADDEDFILE = "added.txt"

@dataclass
class AddedTrade(Trade):
	captures: Optional[List[str]] = field(default_factory=list)	# the files dropped, where they were
	renamed: Optional[List[str]] = field(default_factory=list)	# and the names they take, in the same order

def copyas(cls, t, **more):
	"""a new cls (Trade or AddedTrade) with the trade data of t"""
	return cls(**{f.name: getattr(t, f.name) for f in fields(Trade)}, **more)

def pending(rb) -> list:
	"""the AddedTrades of the list of rb"""
	if rb is None or not rb.dir or not os.path.exists(rb.path(ADDEDFILE)):
		return []
	added, errors = load_objects_from_csv(rb.path(ADDEDFILE), AddedTrade)
	for e in errors:
		print(f"rb: {rb.path(ADDEDFILE)}: row {e['row']}: {', '.join(e['errors'])}", file=sys.stderr)
	return added

def keep(rb, added) -> None:
	"""make added the list of rb"""
	if added:
		write_objects_to_csv(rb.path(ADDEDFILE), added, AddedTrade)
	elif os.path.exists(rb.path(ADDEDFILE)):
		os.remove(rb.path(ADDEDFILE))

def find(trades, number):
	return next((t for t in trades if t.trade == number), None)

def files(a) -> list[tuple[str, str]]:
	"""(where it was, the name it takes) of each capture of AddedTrade a"""
	return list(zip(a.captures or [], a.renamed or []))

def whereis(was, now):
	"""where a capture is: a crash may have come before it was renamed. None if gone"""
	return next((p for p in (now, was) if os.path.exists(p)), None)

def newname(src, copy) -> str:
	"""the name capture src takes in its folder, that of its copy in the
	roadbook; its own when there is a file called so"""
	name = os.path.splitext(os.path.basename(copy))[0] + os.path.splitext(src)[1]
	p = os.path.join(os.path.dirname(src), name)
	return src if os.path.exists(p) else p

def move(src, dst) -> None:
	"""rename a capture, unless there is a file called dst; one that can't
	be renamed keeps its name"""
	if src == dst or not os.path.exists(src) or os.path.exists(dst):
		return
	try:
		os.rename(src, dst)
	except OSError as e:
		print(f"rb: can't rename {src} to {dst}: {e}", file=sys.stderr)

def note(rb, t, captures) -> None:
	"""trade t was accepted, with captures dropped on it, (file, its copy
	in the roadbook) each: into the list, or again in it if it was there.
	The list is written before they are renamed, for a crash in between"""
	if not rb.dir:
		return
	added = pending(rb)
	old = find(added, t.trade)
	names = files(old) if old is not None else []
	if old is not None:
		added.remove(old)
	names += [(src, newname(src, copy)) for src, copy in captures]
	keep(rb, added + [copyas(AddedTrade, t, captures=[was for was, _ in names], renamed=[now for _, now in names])])
	for was, now in names:
		move(was, now)

def drop(rb, numbers=None) -> None:
	"""forget the trades with those numbers (None: all): deleted, or left
	unsaved on purpose. Their captures stay, with the names they had"""
	added = pending(rb)
	gone = [a for a in added if numbers is None or a.trade in numbers]
	for a in gone:
		for was, now in files(a):
			move(now, was)
	if gone:
		keep(rb, [a for a in added if a not in gone])

def lost(rb) -> list:
	"""those of the list the roadbook in memory does not have"""
	return [a for a in pending(rb) if find(rb.trades, a.trade) is None]

def putback(rb, added) -> None:
	"""add to the roadbook the trades of the list it lost"""
	for a in added:
		t = copyas(Trade, a)
		# its copies in the roadbook, else the captures dropped
		t.graf = [g for g in a.graf or [] if os.path.exists(g)] or [p for p in (whereis(*f) for f in files(a)) if p]
		rb.defaultsfortrade(t)
		rb.trades.append(t)
	if added:
		rb.dirty = True

def settle(rb) -> list[str]:
	"""check the list against the roadbook on disk, read again: the trades
	there leave it, their captures going to the Trash. Returns what is
	wrong, one line each; a trade not on disk stays in the list"""
	added = pending(rb)
	if not added:
		return []
	saved = RoadBook()
	saved.load(rb.dir)
	left, wrong = [], []
	for a in added:
		t = find(saved.trades, a.trade)
		if t is None:
			left.append(a)
			wrong.append(f"Trade {a.trade} is not in the roadbook saved.")
			continue
		for g in t.graf or []:
			if not os.path.exists(g):
				wrong.append(f"Trade {a.trade}: its capture {g} is not there.")
		for was, now in files(a):
			c = whereis(was, now)
			if c is None:
				continue	# moved by someone else
			if not any(safecopy(c, g) for g in t.graf or []):
				move(now, was)
				wrong.append(f"Trade {a.trade}: {whereis(now, was)} has no good copy in the roadbook, so it was left there.")
			elif not totrash(c):
				wrong.append(f"Trade {a.trade}: {c} could not be moved to the Trash.")
	keep(rb, left)
	return wrong
