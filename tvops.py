#
# The list of trades TradingView exports from the Strategy Tester or from
# paper trading (List of Trades ▸ Export): a CSV with a row for the entry
# and one for the exit of each trade, under its number, in Spanish or in
# English. read() makes them operations; totrade() makes a trade of the
# roadbook of one. No widgets, so it runs on its own too:
#
#	python3 tvops.py operations.csv
#
# lists the operations of the file.
#
import csv
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

# the columns used, by what their headers start with, lowercase, without accents
COLUMNS = {
	"symbol": ("simbolo", "symbol"),
	"number": ("numero de operacion", "n.º de operacion", "num. de operacion", "trade #", "trade number", "trade"),
	"type": ("tipo", "type"),
	"when": ("fecha y hora", "fecha/hora", "date/time", "date and time", "fecha", "date"),
	"price": ("precio", "price"),
	"size": ("tamano (cant", "cantidad", "contratos", "size (qty", "contracts", "quantity", "qty"),
	"pnl": ("pyg netas", "pyg neto", "beneficio neto", "net p&l", "profit", "p&l"),
	"commission": ("comision", "commission"),
}
MONTHS = {m: k + 1 for k, ms in enumerate((
	"ene jan", "feb", "mar", "abr apr", "may", "jun", "jul", "ago aug", "sep sept set", "oct", "nov", "dic dec"))
	for m in ms.split()}

def plain(s):
	"""s lowercase, without accents, and its spaces made single"""
	tr = str.maketrans("áéíóúüñ", "aeiouun")
	return re.sub(r"\s+", " ", (s or "").strip().lower().translate(tr))

def columns(header):
	"""{name: index} of the columns of COLUMNS in header"""
	h = [plain(x) for x in header]
	out = {}
	for name, starts in COLUMNS.items():
		for st in starts:	# the longest names first, as given
			k = next((i for i, x in enumerate(h) if x.startswith(st) and i not in out.values()), None)
			if k is not None:
				out[name] = k
				break
	return out

def number(s):
	"""the number in text s (1.234,5 or 1,234.5 or 1234.5), or None"""
	s = (s or "").strip().replace("−", "-").replace(" ", "").replace(" ", "")
	if not s:
		return None
	if "," in s and "." in s:	# the last one is the decimal point
		s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
	elif "," in s:
		s = s.replace(",", ".")
	try:
		return float(s)
	except ValueError:
		return None

def when(s):
	"""the date and time of text s, naive: "27 nov 2026, 16:37",
	"2026-11-27 16:37", "Nov 27, 2026, 16:37"; None if it isn't one"""
	s = plain(s).replace(",", " ")
	for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
		try:
			return datetime.strptime(" ".join(s.split()), f)
		except ValueError:
			pass
	m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
	if not m:
		return None
	rest = s[:m.start()] + " " + s[m.end():]
	mon = next((MONTHS[w.rstrip(".")] for w in re.findall(r"[a-z]+\.?", rest) if w.rstrip(".") in MONTHS), None)
	nums = [int(x) for x in re.findall(r"\d+", rest)]
	year = next((x for x in nums if x > 31), None)
	day = next((x for x in nums if 1 <= x <= 31), None)
	if mon is None or year is None or day is None:
		return None
	hh, mm = int(m.group(1)), int(m.group(2))
	if "pm" in rest and hh < 12:
		hh += 12
	if "am" in rest and hh == 12:
		hh = 0
	try:
		return datetime(year, mon, day, hh, mm, int(m.group(3) or 0))
	except ValueError:
		return None

@dataclass
class Op:
	"""a trade of the CSV: its times are as the file has them (the time
	zone of the TradingView account), naive"""
	number: int
	symbol: str
	dir: int		# 1 long, -1 short
	at: datetime
	price: float
	size: float
	exitat: Optional[datetime] = None
	exitprice: Optional[float] = None
	pnl: Optional[float] = None
	commission: Optional[float] = None

	def points(self):
		"""its points won (or lost), None while open"""
		if self.exitprice is None:
			return None
		return round(self.dir * (self.exitprice - self.price), 6)

def ispositions(path):
	"""whether the file at path is a list of trades of TradingView, by its header"""
	if not str(path).lower().endswith(".csv"):
		return False
	try:
		with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
			head = f.readline()
	except OSError:
		return False
	try:
		dialect = csv.Sniffer().sniff(head, delimiters=",;\t")
	except csv.Error:
		dialect = csv.excel
	row = next(csv.reader([head], dialect), [])
	return all(c in columns(row) for c in ("number", "type", "when", "price"))

def read(path):
	"""the operations of the CSV at path, in order of entry: ([Op], [why
	rows were left out])"""
	with open(path, newline="", encoding="utf-8-sig") as f:
		text = f.read()
	dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
	rows = list(csv.reader(text.splitlines(), dialect))
	if not rows:
		return [], ["the file is empty"]
	cols = columns(rows[0])
	need = [c for c in ("number", "type", "when", "price") if c not in cols]
	if need:
		raise ValueError("not a list of trades of TradingView: no column for " + ", ".join(need))
	def get(r, name):
		k = cols.get(name)
		return r[k] if k is not None and k < len(r) else ""
	ops, bad = {}, []
	for n, r in enumerate(rows[1:], 2):
		if not any(x.strip() for x in r):
			continue
		kind = plain(get(r, "type"))
		no = number(get(r, "number"))
		at = when(get(r, "when"))
		price = number(get(r, "price"))
		if no is None or at is None or price is None or not kind:
			bad.append(f"line {n}: not a trade's entry or exit")
			continue
		entry = "entrada" in kind or "entry" in kind
		d = -1 if ("corto" in kind or "short" in kind) else 1
		o = ops.get(int(no))
		if o is None:
			o = ops[int(no)] = Op(int(no), get(r, "symbol").strip(), d, at, price, number(get(r, "size")) or 1)
		pnl, com = number(get(r, "pnl")), number(get(r, "commission"))
		if entry:
			o.dir, o.at, o.price = d, at, price
			o.size = number(get(r, "size")) or o.size
		else:
			o.exitat, o.exitprice = at, price
		o.pnl = pnl if pnl is not None else o.pnl
		o.commission = com if com is not None else o.commission
	out = sorted(ops.values(), key=lambda o: (o.at, o.number))
	for o in out:
		if o.exitat is not None and o.exitat < o.at:	# no entry row: its exit stood for it
			bad.append(f"trade {o.number}: no entry")
	return [o for o in out if o.exitat is None or o.exitat >= o.at], bad

def root(symbol):
	"""the instrument of a TradingView symbol: CME_MINI:MNQZ2026 and MNQ1! are MNQ"""
	s = (symbol or "").split(":")[-1].strip()
	s = re.sub(r"\d!$", "", s)
	m = re.match(r"^([A-Z0-9]{1,5}?)[FGHJKMNQUVXZ](\d{2}|\d{4})$", s)
	return m.group(1) if m else s

# ---------------------------------------------------------------- time zones

ZONES = ("", "Europe/Madrid", "Europe/London", "America/New_York", "America/Chicago", "UTC")	# "" is this computer's

def epoch(dt, zone=""):
	"""the seconds since 1970 of naive dt in time zone zone ("" local)"""
	if not zone:
		return int(dt.timestamp())
	from zoneinfo import ZoneInfo
	return int(dt.replace(tzinfo=ZoneInfo(zone)).timestamp())

def tolocal(dt, zone=""):
	"""naive dt of time zone zone as the naive local time of this computer"""
	if not zone:
		return dt
	return datetime.fromtimestamp(epoch(dt, zone))

def fits(ops, data, zone=""):
	"""how many of ops have their entry and exit prices in the candles of
	data (a djdata.Candles reading) at their times in zone, and of how many
	there are candles"""
	import djdata
	ok = n = 0
	for o in ops:
		for at, p in ((o.at, o.price), (o.exitat, o.exitprice)):
			if at is None:
				continue
			k = djdata.candleat(data, epoch(at, zone))
			if k is None:
				continue
			n += 1
			ok += data.l[k] - 0.01 <= p <= data.h[k] + 0.01
	return ok, n

def guesszone(ops, dir):
	"""the time zone of ZONES the times of ops are in, as the candles of
	DayJournal folder dir agree with their prices; None when they can't tell"""
	import djdata
	if not ops or not dir:
		return None
	t0 = min(epoch(o.at) for o in ops) - 86400
	t1 = max(epoch(o.exitat or o.at) for o in ops) + 86400
	try:
		data = djdata.candles(dir, t0, t1)
	except (OSError, ValueError):
		return None
	if data is None:
		return None
	best = None
	for z in ZONES:
		ok, n = fits(ops, data, z)
		if n and (best is None or ok > best[1]):
			best = (z, ok)
	return best[0] if best and best[1] > 0 else None

# ---------------------------------------------------------------- trades

def totrade(o, rb, setup=None, zone=""):
	"""a Trade of the roadbook rb (number 0, no graphs yet) for operation o,
	its times in zone made local ones: its points out, the target or stop
	reached as the trade form makes them from the entry and exit prices,
	and its result in money from the file"""
	from data import Dir, Trade
	t = Trade()
	name = root(o.symbol)
	t.instrument = rb.instrumentname(name) if rb is not None else name
	if t.instrument == name and rb is not None:	# the whole symbol may be an aka
		t.instrument = rb.instrumentname(o.symbol.split(":")[-1])
	t.setup = setup or None
	at = tolocal(o.at, zone)
	t.datein, t.timein = at.date(), at.time().replace(second=0, microsecond=0)
	t.dir = Dir.Long if o.dir > 0 else Dir.Short
	t.lots = o.size or 1
	t.pricein = o.price
	if o.exitprice is not None:
		ex = tolocal(o.exitat, zone)
		t.timeout = ex.time().replace(second=0, microsecond=0)
		t.out = o.points()
		t.priceout = o.exitprice
		if t.out >= 0:
			t.tp, t.stop = t.out, 0.0
			t.pricetp = o.exitprice
		else:
			t.tp, t.stop = 0.0, -t.out
	t.euros = o.pnl if o.pnl is not None else 0.0
	t.notes = f"TradingView {o.symbol.split(':')[-1]} #{o.number}"
	t.has = set()
	t.graf = []
	return t

def known(t, trades):
	"""the trade of trades that is t (same instrument, day, entry time and
	direction), or None"""
	for x in trades:
		if (x.instrument, x.datein, x.timein, x.dir) == (t.instrument, t.datein, t.timein, t.dir):
			return x
	return None

def main(args):
	if len(args) != 1:
		print("usage: tvops.py operations.csv", file=sys.stderr)
		return 2
	ops, bad = read(args[0])
	for o in ops:
		print(f"{o.number:4d} {root(o.symbol):6s} {'Long ' if o.dir > 0 else 'Short'} {o.at:%Y-%m-%d %H:%M} {o.price:10.2f}"
			+ (f" -> {o.exitat:%H:%M} {o.exitprice:10.2f} {o.points():+8.2f} pts" if o.exitprice is not None else "   open")
			+ (f" {o.pnl:+9.2f}" if o.pnl is not None else ""))
	for b in bad:
		print(b, file=sys.stderr)
	return 0

if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
