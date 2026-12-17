#
# The trades added and not yet known to be saved: a list of its own, apart
# from the roadbook in memory, to notice any the roadbook loses. It is
# added.txt in the roadbook's folder: a copy of each trade as it was
# accepted, with the captures dropped on it. Once trades.csv, read again
# from the disk, has the trade and a copy of its captures, these go to the
# Trash and the trade leaves the list. Until then they are not touched.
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

def note(rb, t, captures) -> None:
	"""trade t was accepted, with captures dropped on it, already copied
	into the roadbook: into the list, or again in it if it was there"""
	if not rb.dir:
		return
	added = pending(rb)
	old = find(added, t.trade)
	if old is not None:
		added.remove(old)
		captures = (old.captures or []) + [c for c in captures if c not in (old.captures or [])]
	keep(rb, added + [copyas(AddedTrade, t, captures=list(captures))])

def drop(rb, numbers=None) -> None:
	"""forget the trades with those numbers (None: all): deleted, or left
	unsaved on purpose. Their captures stay where they were"""
	added = pending(rb)
	if added:
		keep(rb, [a for a in added if numbers is not None and a.trade not in numbers])

def lost(rb) -> list:
	"""those of the list the roadbook in memory does not have"""
	return [a for a in pending(rb) if find(rb.trades, a.trade) is None]

def putback(rb, added) -> None:
	"""add to the roadbook the trades of the list it lost"""
	for a in added:
		t = copyas(Trade, a)
		# its copies in the roadbook, else the captures dropped
		t.graf = [g for g in a.graf or [] if os.path.exists(g)] or [c for c in a.captures or [] if os.path.exists(c)]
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
		for c in a.captures or []:
			if not os.path.exists(c):
				continue	# moved by someone else
			if not any(safecopy(c, g) for g in t.graf or []):
				wrong.append(f"Trade {a.trade}: {c} has no good copy in the roadbook, so it was left there.")
			elif not totrash(c):
				wrong.append(f"Trade {a.trade}: {c} could not be moved to the Trash.")
	keep(rb, left)
	return wrong
