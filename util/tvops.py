#
# The trades of a CSV TradingView exports, in Spanish or in English: the
# list of trades of the Strategy Tester or of paper trading (List of Trades
# ▸ Export: a row for the entry and one for the exit of each trade, under
# its number), or the history of orders of paper trading (Order History ▸
# Export: each order with its side, type, prices, state and times), which
# also has the stop and the target of each trade. It reads too the
# Performance.csv of Tradovate (a row per trade: its buy and its sell, with
# their prices and times; a short one sold first). read() makes operations
# of any; totrade() makes a trade of RoadBook of one. The same file is
# in RoadBook and in DayJournal. No widgets, so it runs on its own too:
#
#	python3 tvops.py operations.csv
#
# lists the operations of the file.
#
import csv
import re
import sys
from dataclasses import dataclass
from datetime import datetime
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
# those of the history of orders
ORDERCOLUMNS = {
	"symbol": ("simbolo", "symbol"),
	"side": ("lado", "side"),
	"type": ("tipo", "type"),
	"qty": ("cantidad", "qty", "quantity"),
	"limit": ("precio limite", "limit price"),
	"stop": ("precio stop", "stop price"),
	"fill": ("precio de ejecucion", "fill price", "avg fill price", "avg. fill price"),
	"state": ("estado", "status"),
	"commission": ("comision", "commission"),
	"placed": ("hora de emision", "placing time", "placed time", "create time"),
	"closed": ("hora de cierre", "closing time", "close time", "update time"),
	"id": ("id de orden", "order id", "id"),
}
# those of Tradovate's Performance.csv
TDVCOLUMNS = {
	"symbol": ("symbol",),
	"qty": ("qty",),
	"buy": ("buyprice",),
	"sell": ("sellprice",),
	"pnl": ("pnl",),
	"bought": ("boughttimestamp",),
	"sold": ("soldtimestamp",),
}
# the type of trade (Trade.type) each source gets by default: paper
# trading (TradingView) is demo, Tradovate's trades are real
DEFTYPE = {"tv": "D", "tradovate": "R"}
TYPES = {"D": "demo", "R": "real", "B": "backtest"}	# RoadBook's, unless renamed there
MONTHS = {m: k + 1 for k, ms in enumerate((
	"ene jan", "feb", "mar", "abr apr", "may", "jun", "jul", "ago aug", "sep sept set", "oct", "nov", "dic dec"))
	for m in ms.split()}

def plain(s):
	"""s lowercase, without accents, and its spaces made single"""
	tr = str.maketrans("áéíóúüñ", "aeiouun")
	return re.sub(r"\s+", " ", (s or "").strip().lower().translate(tr))

def columns(header, cols=COLUMNS):
	"""{name: index} of the columns of cols in header"""
	h = [plain(x) for x in header]
	out = {}
	for name, starts in cols.items():
		for st in starts:	# the longest names first, as given
			k = next((i for i, x in enumerate(h) if x.startswith(st) and i not in out.values()), None)
			if k is not None:
				out[name] = k
				break
	return out

def number(s):
	"""the number in text s (1.234,5 or 1,234.5 or 1234.5, maybe as
	money: $(1.40) or -$1.40 is -1.4), or None"""
	s = (s or "").strip().replace("−", "-").replace(" ", "").replace(" ", "")
	s = s.replace("$", "").replace("€", "")
	if s.startswith("(") and s.endswith(")"):
		s = "-" + s[1:-1]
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

def when(s, us=False):
	"""the date and time of text s, naive: "27 nov 2026, 16:37",
	"2026-11-27 16:37", "Nov 27, 2026, 16:37"; None if it isn't one.
	With us, 10/26/2026 is month/day/year (Tradovate), not day/month"""
	s = plain(s).replace(",", " ")
	fmts = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M",
		"%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")
	if us:
		fmts = ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M") + fmts
	for f in fmts:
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
	stop: Optional[float] = None	# the prices of its stop and its target, when known (history of orders)
	target: Optional[float] = None
	source: str = "tv"	# where it came from: "tv" (TradingView) or "tradovate"
	type: Optional[str] = None	# the type of its trade (B, D, R...); None: that of its source

	def ttype(self):
		"""the type its trade gets: its own, or that of its source"""
		return self.type or DEFTYPE.get(self.source, "D")

	def points(self):
		"""its points won (or lost), None while open"""
		if self.exitprice is None:
			return None
		return round(self.dir * (self.exitprice - self.price), 6)

def kind(path):
	"""what the CSV at path is, by its header: "trades" (a list of trades),
	"orders" (a history of orders), "tradovate" (Tradovate's Performance.csv)
	or None"""
	if not str(path).lower().endswith(".csv"):
		return None
	try:
		with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
			head = f.readline()
	except OSError:
		return None
	try:
		dialect = csv.Sniffer().sniff(head, delimiters=",;\t")
	except csv.Error:
		dialect = csv.excel
	row = next(csv.reader([head], dialect), [])
	if istradovate(row):
		return "tradovate"
	if all(c in columns(row, ORDERCOLUMNS) for c in ("side", "type", "fill", "state", "closed")):
		return "orders"
	if all(c in columns(row) for c in ("number", "type", "when", "price")):
		return "trades"
	return None

def istradovate(header):
	"""whether header is that of Tradovate's Performance.csv"""
	return all(c in columns(header, TDVCOLUMNS) for c in ("buy", "sell", "bought", "sold"))

def ispositions(path):
	"""whether the file at path is a list of trades or a history of orders
	of TradingView, or Tradovate's trades, by its header"""
	return kind(path) is not None

def read(path):
	"""the operations of the CSV at path, in order of entry: ([Op], [why
	rows were left out])"""
	with open(path, newline="", encoding="utf-8-sig") as f:
		text = f.read()
	dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
	rows = list(csv.reader(text.splitlines(), dialect))
	if not rows:
		return [], ["the file is empty"]
	if istradovate(rows[0]):
		return fromtradovate(rows, columns(rows[0], TDVCOLUMNS))
	ocols = columns(rows[0], ORDERCOLUMNS)
	if all(c in ocols for c in ("side", "type", "fill", "state", "closed")):
		return fromorders(rows, ocols)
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

def fromorders(rows, cols):
	"""the operations of the rows of a history of orders (header first),
	cols its columns: ([Op], [why rows were left out]). The orders filled,
	in time, open and close the position of each symbol; while one is open,
	the orders of the other side placed are its exits: the first stop is
	its stop and the first limit or take profit its target"""
	def get(r, name):
		k = cols.get(name)
		return r[k].strip() if k is not None and k < len(r) else ""
	orders, bad = [], []
	for n, r in enumerate(rows[1:], 2):
		if not any(x.strip() for x in r):
			continue
		side = plain(get(r, "side"))
		d = 1 if side.startswith(("compr", "buy")) else -1 if side.startswith(("vend", "sell")) else 0
		placed, closed = when(get(r, "placed")), when(get(r, "closed"))
		if not d or placed is None:
			bad.append(f"line {n}: not an order")
			continue
		state = plain(get(r, "state"))
		filled = state.startswith(("ejecutad", "filled", "executed")) and number(get(r, "fill")) is not None
		orders.append({"n": n, "symbol": get(r, "symbol"), "dir": d, "type": plain(get(r, "type")),
			"qty": number(get(r, "qty")) or 1, "limit": number(get(r, "limit")), "stop": number(get(r, "stop")),
			"fill": number(get(r, "fill")), "filled": filled, "placed": placed, "closed": closed or placed,
			"commission": number(get(r, "commission")), "id": get(r, "id")})
	ops, pos = [], {}	# symbol -> [Op, qty with its sign]
	def isstop(o):
		return "stop" in o["type"] and "limit" not in o["type"] or (o["stop"] is not None and o["limit"] is None)
	for o in sorted(orders, key=lambda o: (o["closed"] if o["filled"] else o["placed"], o["placed"], o["n"])):
		sym = o["symbol"]
		p = pos.get(sym)
		if p is not None and o["dir"] != p[0].dir:	# an exit of the open one, filled or not
			op = p[0]
			if o["placed"] >= op.at:
				if isstop(o):
					if op.stop is None:
						op.stop = o["stop"]
				elif op.target is None:
					op.target = o["limit"]
		if not o["filled"]:
			continue
		if p is None:	# a new position
			op = Op(len(ops) + 1, sym, o["dir"], o["closed"], o["fill"], o["qty"], commission=o["commission"])
			ops.append(op)
			pos[sym] = [op, o["dir"] * o["qty"]]
			continue
		op, q = p
		q += o["dir"] * o["qty"]
		if o["commission"] is not None:
			op.commission = (op.commission or 0) + o["commission"]
		if o["dir"] == op.dir:	# added to: the entry, its mean price
			op.price = round((op.price * op.size + o["fill"] * o["qty"]) / (op.size + o["qty"]), 6)
			op.size += o["qty"]
			p[1] = q
		elif q * op.dir <= 0:	# closed (or turned, which opens another)
			op.exitat, op.exitprice = o["closed"], o["fill"]
			del pos[sym]
			if q:
				nop = Op(len(ops) + 1, sym, o["dir"], o["closed"], o["fill"], abs(q))
				ops.append(nop)
				pos[sym] = [nop, q]
		else:	# part of it closed: kept open, its exit the last one
			op.exitprice = o["fill"]
			p[1] = q
	return [o for o in ops if o.exitat is not None], bad + [f"trade {o.number}: still open" for o in ops if o.exitat is None]

def fromtradovate(rows, cols):
	"""the operations of the rows of Tradovate's Performance.csv (header
	first), cols its columns: ([Op], [why rows were left out]). Each row
	is a trade: long when bought first, short when sold first"""
	def get(r, name):
		k = cols.get(name)
		return r[k].strip() if k is not None and k < len(r) else ""
	ops, bad = [], []
	for n, r in enumerate(rows[1:], 2):
		if not any(x.strip() for x in r):
			continue
		buy, sell = number(get(r, "buy")), number(get(r, "sell"))
		bought, sold = when(get(r, "bought"), us=True), when(get(r, "sold"), us=True)
		if None in (buy, sell, bought, sold):
			bad.append(f"line {n}: not a trade")
			continue
		qty = number(get(r, "qty")) or 1
		sym = get(r, "symbol")
		if sold < bought:
			o = Op(0, sym, -1, sold, sell, qty, bought, buy, source="tradovate")
		else:
			o = Op(0, sym, 1, bought, buy, qty, sold, sell, source="tradovate")
		o.pnl = number(get(r, "pnl"))
		ops.append(o)
	ops.sort(key=lambda o: o.at)
	for k, o in enumerate(ops, 1):
		o.number = k
	return ops, bad

FIELDS = ("number", "symbol", "dir", "at", "price", "size", "exitat", "exitprice", "pnl", "commission",
	"stop", "target", "source", "type")

def todict(o):
	"""operation o as a dict of JSON, its times as ISO text (DayJournal
	sends the trades picked to RoadBook so)"""
	d = {k: getattr(o, k) for k in FIELDS}
	for k in ("at", "exitat"):
		d[k] = d[k].isoformat() if d[k] is not None else None
	return d

def fromdict(d):
	"""the operation of dict d (see todict)"""
	kw = {k: d.get(k) for k in FIELDS}
	kw["source"] = kw["source"] or "tv"	# sent by an older DayJournal
	for k in ("at", "exitat"):
		kw[k] = datetime.fromisoformat(kw[k]) if kw[k] else None
	return Op(**kw)

# instruments whose charts and data are those of another: Tradovate's nano
# Nasdaq (NNQ) is traded on the micro's (MNQ) prices
SAMEAS = {"NNQ": "MNQ"}

def root(symbol):
	"""the instrument of a TradingView or Tradovate symbol: CME_MINI:MNQZ2026,
	MNQ1! and MNQZ6 are MNQ, and so is NNQZ6 (see SAMEAS)"""
	s = (symbol or "").split(":")[-1].strip()
	s = re.sub(r"\d!$", "", s)
	m = re.match(r"^([A-Z0-9]{1,5}?)[FGHJKMNQUVXZ](\d{1,2}|\d{4})$", s)
	r = m.group(1) if m else s
	return SAMEAS.get(r, r)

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

def candleat(data, s):
	"""the index of the candle of data (with t, its UTC starts, and tf)
	that has UTC time s, or None"""
	if data is None or not len(data.t):
		return None
	lo, hi = 0, len(data.t)
	while lo < hi:	# the last start at or before s
		m = (lo + hi) // 2
		if data.t[m] <= s:
			lo = m + 1
		else:
			hi = m
	k = lo - 1
	if k < 0 or s >= data.t[k] + data.tf * 60:
		return None
	return k

def fits(ops, data, zone=""):
	"""how many of ops have their entry and exit prices in the candles of
	data (RoadBook's djdata.Candles or DayJournal's m15.Data: t, tf, h and
	l) at their times in zone, and of how many there are candles"""
	ok = n = 0
	for o in ops:
		for at, p in ((o.at, o.price), (o.exitat, o.exitprice)):
			if at is None:
				continue
			k = candleat(data, epoch(at, zone))
			if k is None:
				continue
			n += 1
			ok += data.l[k] - 0.01 <= p <= data.h[k] + 0.01
	return ok, n

def span(ops):
	"""(t0, t1), UTC seconds, a day before and after the times of ops, whatever their zone"""
	return min(epoch(o.at) for o in ops) - 86400, max(epoch(o.exitat or o.at) for o in ops) + 86400

def guesszone(ops, data):
	"""the time zone of ZONES the times of ops are in, as the candles of
	data (see fits) agree with their prices; None when they can't tell"""
	if not ops or data is None:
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
		# as the trade form makes them of its prices: a win reaches its
		# target, at its stop when there is one; a loss its stop. The
		# stop and target given (set in DayJournal) are their points
		if t.out >= 0:
			t.tp, t.stop = t.out, 0.0
			t.pricetp = o.exitprice
		else:
			t.tp, t.stop = 0.0, -t.out
		if o.stop is not None and o.dir * (o.price - o.stop) > 0:
			t.stop = round(o.dir * (o.price - o.stop), 6)
		if t.out < 0 and o.target is not None and o.dir * (o.target - o.price) > 0:	# a loss: the target it missed
			t.tp = round(o.dir * (o.target - o.price), 6)
		if o.stop is not None:
			t.pricestop = o.stop
		if o.target is not None:
			t.pricetp = o.target
	t.euros = o.pnl if o.pnl is not None else 0.0
	t.type = o.ttype()
	# where it came from: the trade of TradingView or Tradovate
	t.notes = f"(TDV#{o.number})" if o.source == "tradovate" else f"(TV#{o.number})"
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
			+ (f" {o.pnl:+9.2f}" if o.pnl is not None else "")
			+ (f"  stop {o.stop:g}" if o.stop is not None else "") + (f"  target {o.target:g}" if o.target is not None else ""))
	for b in bad:
		print(b, file=sys.stderr)
	return 0

if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
