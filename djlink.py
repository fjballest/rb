#
# The DayJournal button of the graphics window: DayJournal shows the day of
# the trade, zoomed on its entry, in the journal with data of its
# instrument. DayJournal gets the trade in a goto request on its local
# socket, and is started first when it is not running (util/applink.py,
# link.py in DayJournal).
#
import os
from datetime import datetime

from util import applink

SERVER = applink.DJ
APP = applink.DJ	# its program, dayjournal3.app on macOS

def request(t, inst=None, **more):
	"""the arguments of the goto request for trade t, or None without a date and an entry time;
	inst, its Instrument, gives the names it goes by. Times are the local
	ones of the trade, sent as seconds since 1970; out, stop and tp are its
	points out, to the stop and to the target, for DayJournal to find its
	prices in its candles. more are added to it: multitf (show it in the
	multi-TF view), capture (a PNG to save that view at)"""
	if t is None or t.datein is None or t.timein is None:
		return None
	at = datetime.combine(t.datein, t.timein).timestamp()
	ex = None
	if t.timeout is not None:
		ex = datetime.combine(t.datein, t.timeout).timestamp()
		if ex < at:	# out after midnight
			ex += 86400
	names = []
	if inst is not None:
		aka = inst.aka.split(";") if isinstance(inst.aka, str) else (inst.aka or [])
		names = [x.strip() for x in aka if x and x.strip()]
	d = getattr(t.dir, "name", str(t.dir)).lower()
	def num(x):
		try:
			return float(x) if x is not None and x == x else None
		except (TypeError, ValueError):
			return None
	return dict({"instrument": t.instrument or "", "names": names, "at": int(at),
		"exitat": int(ex) if ex is not None else None, "dir": -1 if d.startswith("s") else 1,
		"trade": t.trade, "out": num(t.out), "stop": num(t.stop), "tp": num(t.tp),
		# its prices, when known, which DayJournal takes instead of inferring them
		"price": num(getattr(t, "pricein", None)), "sl": num(getattr(t, "pricestop", None)),
		"tpprice": num(getattr(t, "pricetp", None)), "exitprice": num(getattr(t, "priceout", None)), **more})

def command():
	"""how to start DayJournal here (the tests start none)"""
	return applink.command(APP)

def capture(t, inst, path, wait=120000, pane=False):
	"""have DayJournal save the multi-TF view of trade t, up to its exit,
	at path (with pane, only its m1 pane): None when done, or why not"""
	r = request(t, inst, multitf=True, capture=path, pane=pane)
	if r is None:
		return "The trade needs a date and an entry time."
	got = applink.ask(SERVER, "goto", r, wait)
	if got is None:
		return "DayJournal is not running, or did not answer."
	if got != "ok" or not os.path.exists(path):
		return f"DayJournal could not make it: is the journal of {t.instrument} open there, with data of that day?"
	return None

def goto(t, inst=None, **more):
	"""show trade t in DayJournal (more as for request), starting it when
	it is not running: None when done, or why not"""
	r = request(t, inst, **more)
	if r is None:
		return "The trade needs a date and an entry time."
	got = applink.call(SERVER, "goto", r, 5000, cmd=command(), app="DayJournal")
	if isinstance(got, dict) and got.get("error"):
		return got["error"]
	return None if got == "ok" else "DayJournal could not show it."

# ---------------------------------------------------------------- trades of Import Operations edited there

def finish(end=False):
	"""the trade of Import Operations DayJournal is editing, as it is now
	(the dict it sends as "edited"), or None; with end, its editing ends
	there (the view put back)"""
	got = applink.ask(SERVER, "finish", {"end": bool(end)}, 30000)
	return got.get("edited") if isinstance(got, dict) else None

def notes(number, at, text):
	"""tell DayJournal the notes written here for the trade number (at,
	its entry, seconds since 1970) of Import Operations it may be editing"""
	applink.ask(SERVER, "notes", {"trade": number, "at": at, "notes": text}, 3000)
