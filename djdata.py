#
# The candles DayJournal keeps: a trade's prices inferred from them, as
# DayJournal does with a trade sent to it (see link.infer there). The
# journal folder has the candles of each time frame in files named after
# their first day, MNQ-260311.m1.csv.gz, with the columns time (UTC
# seconds at the start of the candle), open, high, low and close.
#
import fnmatch
import glob
import gzip
import io
import os
import re
from datetime import date, datetime, timedelta, timezone

import numpy as np

DEFAULTDIR = os.path.expanduser("~/u/trade/DayJournalNQ")
KEY = "dayjournaldir"

def folder():
	"""the DayJournal folder whose candles give the prices"""
	from menus import settings
	return str(settings().value(KEY, DEFAULTDIR) or DEFAULTDIR)

def setfolder(path):
	from menus import settings
	settings().setValue(KEY, path)

FILE = re.compile(r"^(.*?)-(\d{6})\.m(\d+)\.csv\.gz$")

def files(dir):
	"""{tf: [(first day, path)...] in order} of the data files under h1 in dir"""
	out = {}
	for p in glob.glob(os.path.join(glob.escape(dir), "*.m*.csv.gz")):
		m = FILE.match(os.path.basename(p))
		if m and int(m.group(3)) < 60:
			d = datetime.strptime(m.group(2), "%y%m%d").date()
			out.setdefault(int(m.group(3)), []).append((d, p))
	return {tf: sorted(v) for tf, v in out.items()}

def symbolof(dir):
	"""the symbol of the data in dir (MNQ), or None"""
	for p in sorted(glob.glob(os.path.join(glob.escape(dir), "*.m*.csv.gz"))):
		m = FILE.match(os.path.basename(p))
		if m:
			return m.group(1)
	return None

def matches(sym, names):
	"""whether symbol sym is one of names: an instrument's name and the
	names it goes by, with * for any letters (NQ*, *nasdaq*)"""
	if not sym:
		return False
	s = sym.lower()
	for n in names:
		n = (n or "").strip().lower()
		if n and (fnmatch.fnmatchcase(s, n) or s == n):
			return True
	return False

class Candles:
	def __init__(self, tf, rows):
		self.tf = tf
		self.t = rows[:, 0].astype(np.int64) if len(rows) else np.zeros(0, np.int64)
		self.h = rows[:, 2] if len(rows) else np.zeros(0)
		self.l = rows[:, 3] if len(rows) else np.zeros(0)

_cache = {}	# path: (mtime, rows)

def readrows(path):
	"""the rows [t, o, h, l, c] of a data file, sorted by time"""
	mt = os.path.getmtime(path)
	c = _cache.get(path)
	if c is not None and c[0] == mt:
		return c[1]
	with gzip.open(path, "rt") as f:
		text = f.read()
	head = [h.strip().lower() for h in text[:text.find("\n")].split(",")]
	cols = [head.index(h) for h in ("time", "open", "high", "low", "close")]
	rows = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1, usecols=cols, ndmin=2, dtype=float)
	rows = rows[np.argsort(rows[:, 0], kind="stable")]
	if len(_cache) > 6:
		_cache.clear()
	_cache[path] = (mt, rows)
	return rows

def candles(dir, t0, t1):
	"""the candles of the lowest time frame in dir from UTC second t0 to
	t1, or None without them"""
	fs = files(dir)
	if not fs:
		return None
	tf = min(fs)
	lst = fs[tf]
	d0 = datetime.fromtimestamp(t0, timezone.utc).date() + timedelta(days=1)
	d1 = datetime.fromtimestamp(t1, timezone.utc).date() + timedelta(days=1)
	k0 = max(0, max((i for i, (d, _) in enumerate(lst) if d <= d0), default=0) - 1)
	k1 = max((i for i, (d, _) in enumerate(lst) if d <= d1), default=0)
	parts = [readrows(p) for _, p in lst[k0:k1 + 1]]
	rows = np.concatenate(parts) if parts else np.zeros((0, 5))
	if len(rows):
		rows = rows[(rows[:, 0] >= t0 - tf * 60) & (rows[:, 0] <= t1)]
		_, first = np.unique(rows[:, 0], return_index=True)
		rows = rows[first]
	return Candles(tf, rows) if len(rows) else None

def candleat(data, s):
	"""the index of the candle of data that has UTC time s, or None"""
	if data is None or not len(data.t):
		return None
	k = int(np.searchsorted(data.t, s, "right")) - 1
	if k < 0 or s >= data.t[k] + data.tf * 60:
		return None
	return k

def infer(data, r):
	"""the prices of trade r ({at, exitat, dir, out, stop, tp}, times in
	seconds since 1970) from the candles of data: {price, exitprice, sl,
	tp}, or None without its entry candle. The entry is in the candle of
	its time and, its points out from it, the exit in the candle of the
	exit; of what that leaves, the part where the candles between them
	don't touch the stop or the target (when they can't have), and its
	middle. As link.infer in DayJournal."""
	at, ex = r["at"], r.get("exitat")
	k = candleat(data, at)
	if k is None:
		return None
	d = 1 if r.get("dir", 1) > 0 else -1
	out, stop, tp = (r.get(x) for x in ("out", "stop", "tp"))
	stop = abs(stop) if stop else None
	tp = abs(tp) if tp else None
	lo, hi = float(data.l[k]), float(data.h[k])

	def within(a, b):
		"""[lo, hi] cut to [a, b], when that leaves some of it"""
		nonlocal lo, hi
		a, b = max(lo, a), min(hi, b)
		if a <= b:
			lo, hi = a, b

	j = candleat(data, ex) if ex else None
	if j is not None and out is not None and j >= k:
		a, b = float(data.l[j]) - d * out, float(data.h[j]) - d * out
		if max(lo, a) <= min(hi, b):
			within(a, b)
		else:	# the candles don't agree with the points: as near as they can be
			e = min(max((a + b) / 2, lo), hi)
			lo = hi = e
		if j > k + 1:
			hs, ls = float(data.h[k + 1:j].max()), float(data.l[k + 1:j].min())
			if d > 0:
				if stop:
					within(lo, ls + stop)	# not stopped before
				if tp:
					within(hs - tp, hi)	# no target before
			else:
				if stop:
					within(hs - stop, hi)
				if tp:
					within(lo, ls + tp)
	price = round((lo + hi) / 2, 2)
	return {"price": price,
		"exitprice": round(price + d * out, 2) if j is not None and out is not None else None,
		"sl": round(price - d * stop, 2) if stop else None,
		"tp": round(price + d * tp, 2) if tp else None}

def request(t):
	"""{at, exitat, dir, out, stop, tp} of trade t, or None without a date
	and an entry time; its times are the local ones of the trade"""
	if t is None or t.datein is None or t.timein is None:
		return None
	at = datetime.combine(t.datein, t.timein).timestamp()
	ex = None
	if t.timeout is not None:
		ex = datetime.combine(t.datein, t.timeout).timestamp()
		if ex < at:	# out after midnight
			ex += 86400
	d = getattr(t.dir, "name", str(t.dir)).lower()
	def num(x):
		try:
			return float(x) if x is not None and x == x else None
		except (TypeError, ValueError):
			return None
	return {"at": int(at), "exitat": int(ex) if ex is not None else None, "dir": -1 if d.startswith("s") else 1,
		"out": num(t.out), "stop": num(t.stop), "tp": num(t.tp)}

def names(t, inst):
	"""the names trade t's instrument goes by"""
	out = [t.instrument] if t.instrument else []
	if inst is not None:
		aka = inst.aka.split(";") if isinstance(inst.aka, str) else (inst.aka or [])
		out += [x.strip() for x in aka if x and x.strip()]
	return out

def inferprices(trades, findinst, dir=None):
	"""set the prices of trades from the candles in DayJournal folder dir:
	(how many changed, [(trade, why not)...])"""
	dir = dir or folder()
	if not os.path.isdir(dir):
		return 0, [(t, f"there is no folder {dir}") for t in trades]
	sym = symbolof(dir)
	n, bad = 0, []
	for t in trades:
		r = request(t)
		if r is None:
			bad.append((t, "no date or entry time"))
			continue
		if not matches(sym, names(t, findinst(t.instrument))):
			bad.append((t, f"{t.instrument or 'no instrument'} is not {sym or 'the data there'}"))
			continue
		c = candles(dir, r["at"] - 3600, (r["exitat"] or r["at"]) + 3600)
		pr = infer(c, r) if c is not None else None
		if pr is None:
			bad.append((t, "no candles then"))
			continue
		new = (pr["price"], pr["sl"], pr["tp"], pr["exitprice"])
		if new != (t.pricein, t.pricestop, t.pricetp, t.priceout):
			t.pricein, t.pricestop, t.pricetp, t.priceout = new
			n += 1
	return n, bad
