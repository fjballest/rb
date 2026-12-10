#
# The trades of a CSV TradingView exports, in Spanish or in English: the
# list of trades of the Strategy Tester or of paper trading (List of Trades
# ▸ Export: a row for the entry and one for the exit of each trade, under
# its number), or the history of orders of paper trading (Order History ▸
# Export: each order with its side, type, prices, state and times), which
# also has the stop and the target of each trade. It reads too the
# Performance.csv of Tradovate (a row per trade: its buy and its sell, with
# their prices and times; a short one sold first), and its Position
# History.csv, alike. read() makes operations of any; totrade() makes a
# trade of RoadBook of one.
#
# Some files only add to those: TradingView's activity log of paper
# trading (Registro de actividad: every order and every "Modify position
# ... with SL x and TP y", by time), whose first stop after the entry is
# the stop the trade was entered with; and Tradovate's Orders.csv, whose
# bracket stop of a trade is the last one it had (it may have been moved).
# readall() reads the files dropped together: the trades of one with the
# stops of the others. A trade without a stop known gets one of DEFSTOPS
# points (defstop), unless it lost (it was stopped at its exit).
#
# The same file is in RoadBook and in DayJournal. No widgets, so it runs
# on its own too:
#
#	python3 tvops.py operations.csv [activity.csv | Orders.csv]...
#
# lists the operations of the files.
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
	"order": ("num. de orden", "numero de orden", "n.º de orden", "order #", "order id"),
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
# (and of its Position History.csv)
TDVCOLUMNS = {
	"symbol": ("symbol", "contract"),
	"qty": ("qty", "paired qty"),
	"buy": ("buyprice", "buy price"),
	"sell": ("sellprice", "sell price"),
	"pnl": ("pnl", "p/l"),
	"bought": ("boughttimestamp", "bought timestamp"),
	"sold": ("soldtimestamp", "sold timestamp"),
}
# those of Tradovate's Orders.csv
TDVORDERCOLUMNS = {
	"symbol": ("contract",),
	"side": ("b/s",),
	"type": ("type",),
	"status": ("status",),
	"limit": ("limit price",),
	"stop": ("stop price",),
	"placed": ("timestamp",),
	"text": ("text",),
}
# those of TradingView's activity log of paper trading
ACTCOLUMNS = {
	"when": ("hora", "time"),
	"text": ("texto", "text"),
}
# the points of the stop of a trade that has none known, by instrument
# (root); others get DEFRISK of their price, as 20 is of the Nasdaq's
DEFSTOPS = {
	"NQ": 20, "MNQ": 20, "NAS100": 20, "US100": 20, "USTEC": 20,
	"ES": 5, "MES": 5, "SPX500": 5, "US500": 5,
	"YM": 40, "MYM": 40, "US30": 40,
	"RTY": 3, "M2K": 3,
	"FDAX": 20, "FDXM": 20, "FDXS": 20, "DAX": 20, "GER40": 20, "DE40": 20,
	"GC": 5, "MGC": 5, "CL": 0.2, "MCL": 0.2,
}
DEFRISK = 0.00075
# the type of trade (Trade.type) each source gets by default: paper
# trading (TradingView) is demo, Tradovate's trades are real
DEFTYPE = {"tv": "D", "tradovate": "R"}
TYPES = {"D": "demo", "R": "real", "B": "backtest"}	# RoadBook's, unless renamed there
MONTHS = {m: k + 1 for k, ms in enumerate((
	"ene jan", "feb", "mar", "abr apr", "may", "jun", "jul", "ago aug", "sep sept set", "oct", "nov", "dic dec"))
	for m in ms.split()}

def plain(s):
	"""s lowercase, without accents, and its spaces made single"""
	tr = str.maketrans("áéíóúüñТтЕеОоАаСсРрХх", "aeiouunttEeOoAaCcPpXx")	# Cyrillic look-alikes too (TV's "Тexto")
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
	order: str = ""	# the id of its entry order, when known
	stopfrom: str = ""	# where its stop came from: "" its file, "first" the stop it was entered
				# with (activity log), "last" the last one it had (it may have been moved)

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
	"orders" (a history of orders), "tradovate" (Tradovate's Performance.csv
	or Position History.csv), "activity" (TradingView's activity log),
	"tdvorders" (Tradovate's Orders.csv) or None. The last two only add to
	the others (see readall)"""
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
	if all(c in columns(row, TDVORDERCOLUMNS) for c in ("symbol", "side", "type", "stop", "placed")):
		return "tdvorders"
	if len(row) == 2 and len(columns(row, ACTCOLUMNS)) == 2:
		return "activity"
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
	of TradingView, or Tradovate's trades, or one that adds to them, by its header"""
	return kind(path) is not None

def read(path):
	"""the operations of the CSV at path, in order of entry: ([Op], [why
	rows were left out])"""
	rows = rowsof(path)
	if not rows:
		return [], ["the file is empty"]
	if kind(path) in ADDS:
		raise ValueError("it only adds to a list of trades: drop it with one")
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
		what = plain(get(r, "type"))
		no = number(get(r, "number"))
		at = when(get(r, "when"))
		price = number(get(r, "price"))
		if no is None or at is None or price is None or not what:
			bad.append(f"line {n}: not a trade's entry or exit")
			continue
		entry = "entrada" in what or "entry" in what
		d = -1 if ("corto" in what or "short" in what) else 1
		o = ops.get(int(no))
		if o is None:
			o = ops[int(no)] = Op(int(no), get(r, "symbol").strip(), d, at, price, number(get(r, "size")) or 1)
		pnl, com = number(get(r, "pnl")), number(get(r, "commission"))
		if entry:
			o.dir, o.at, o.price = d, at, price
			o.size = number(get(r, "size")) or o.size
			o.order = get(r, "order").strip()
		else:
			o.exitat, o.exitprice = at, price
		o.pnl = pnl if pnl is not None else o.pnl
		o.commission = com if com is not None else o.commission
	out = sorted(ops.values(), key=lambda o: (o.at, o.number))
	for o in out:
		if o.exitat is not None and o.exitat < o.at:	# no entry row: its exit stood for it
			bad.append(f"trade {o.number}: no entry")
	return [o for o in out if o.exitat is None or o.exitat >= o.at], bad

def rowsof(path):
	"""the rows of the CSV at path, its header first"""
	with open(path, newline="", encoding="utf-8-sig") as f:
		text = f.read()
	try:
		dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
	except csv.Error:
		dialect = csv.excel
	return list(csv.reader(text.splitlines(), dialect))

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

# ---------------------------------------------------------------- files dropped together

MAINS = ("trades", "orders", "tradovate")	# the kinds that are lists of trades
ADDS = ("activity", "tdvorders")	# those that only add to them
SOURCE = {"trades": "tv", "orders": "tv", "activity": "tv", "tradovate": "tradovate", "tdvorders": "tradovate"}

def groups(paths):
	"""the files of paths dropped together that go together: [[path]], a
	list for TradingView's and one for Tradovate's, each with its list of
	trades first; files of no kind are left out, and so are those that only
	add when theirs has no list of trades"""
	by = {}
	for p in paths:
		k = kind(p)
		if k is not None:
			by.setdefault(SOURCE[k], []).append((MAINS.index(k) if k in MAINS else 9, p))
	return [[p for _, p in sorted(g, key=lambda x: x[0])] for g in by.values() if min(g)[0] < 9]

def readall(paths):
	"""the operations of the files of one group (see groups): those of
	its list of trades, the first, with the stops the others give and,
	for those that still have none, the stop of defstop; ([Op], [why
	rows were left out], [the paths used])"""
	main = paths[0]
	ops, bad = read(main)
	used = [main]
	for p in paths[1:]:
		k = kind(p)
		if k == "activity":
			n = fromactivity(ops, rowsof(p))
		elif k == "tdvorders":
			n = fromtdvorders(ops, rowsof(p))
		elif k == "orders" and kind(main) == "trades":	# the stops of its history of orders: the last ones
			n = laststops(ops, read(p)[0])
		else:
			bad.append(f"{p.rsplit('/', 1)[-1]}: left out, one list of trades is enough")
			continue
		used.append(p)
		if not n:
			bad.append(f"{p.rsplit('/', 1)[-1]}: no stop for its trades")
	return ops, bad, used

def stopok(o, stop):
	"""whether stop is on the losing side of the entry of o"""
	return stop is not None and o.dir * (o.price - stop) > 0

def fromactivity(ops, rows):
	"""set the stop (and target) of ops, of TradingView, to the first SL
	(and TP) of the activity log of rows (header first) after the fill of
	its entry order (or after its entry, to the minute) and before its
	exit: how many got one"""
	cols = columns(rows[0], ACTCOLUMNS) if rows else {}
	ev = []
	for r in rows[1:]:
		if len(r) <= max(cols.values(), default=0):
			continue
		at, text = when(r[cols["when"]]), r[cols["text"]]
		if at is not None:
			ev.append((at, text))
	ev.sort(key=lambda e: e[0])	# the file has the last first
	fills = {}
	for at, text in ev:
		m = re.search(r"order (\d+) .*executed", text, re.I)
		if m:
			fills.setdefault(m.group(1), at)
	n = 0
	for o in ops:
		t0 = fills.get(o.order) or o.at
		t1 = o.exitat.replace(second=59) if o.exitat else None
		sl = tp = None
		for at, text in ev:
			if at < t0 or (t1 is not None and at > t1):
				continue
			m = re.search(r"symbol (\S+)", text, re.I)
			if m is None or root(m.group(1)) != root(o.symbol):
				continue
			s = re.search(r"\bSL\s+(-?[\d.,]+\d)", text)
			t = re.search(r"\bTP\s+(-?[\d.,]+\d)", text)
			if sl is None and s and stopok(o, number(s.group(1))):
				sl = number(s.group(1))
			if tp is None and t:
				tp = number(t.group(1))
		if sl is not None:
			o.stop, o.stopfrom = sl, "first"
			n += 1
		if tp is not None and o.dir * (tp - o.price) > 0:
			o.target = tp
	return n

def fromtdvorders(ops, rows):
	"""set the stop (and target) of ops, of Tradovate, to those of the
	first stop (and limit) order of the other side placed (Timestamp)
	between its entry and its exit in Orders.csv (rows, header first):
	the last prices of those orders, so their stops may have been moved.
	How many got one"""
	cols = columns(rows[0], TDVORDERCOLUMNS) if rows else {}
	def get(r, name):
		k = cols.get(name)
		return r[k].strip() if k is not None and k < len(r) else ""
	orders = []
	for r in rows[1:]:
		side = plain(get(r, "side"))
		d = 1 if side.startswith("buy") else -1 if side.startswith("sell") else 0
		at = when(get(r, "placed"), us=True)
		if d and at is not None:
			orders.append((at, d, root(get(r, "symbol")), plain(get(r, "type")),
				number(get(r, "stop")), number(get(r, "limit"))))
	orders.sort(key=lambda x: x[0])
	n = 0
	for o in ops:
		sl = tp = None
		for at, d, sym, typ, stop, limit in orders:
			if d == o.dir or sym != root(o.symbol) or at < o.at or (o.exitat and at > o.exitat):
				continue
			if sl is None and "stop" in typ and stopok(o, stop):
				sl = stop
			elif tp is None and typ == "limit" and limit is not None and o.dir * (limit - o.price) > 0:
				tp = limit
		if sl is not None:
			o.stop, o.stopfrom = sl, "last"
			n += 1
		if tp is not None and o.target is None:
			o.target = tp
	return n

def laststops(ops, others):
	"""set the stop of ops to that of the trade of others (read of a
	history of orders of TradingView: the last stops) entered at the
	same minute, side and symbol: how many got one"""
	n = 0
	for o in ops:
		for x in others:
			if (x.dir, root(x.symbol), x.at.replace(second=0)) == (o.dir, root(o.symbol), o.at.replace(second=0)):
				if stopok(o, x.stop):
					o.stop, o.stopfrom = x.stop, "last"
					n += 1
				if x.target is not None and o.target is None:
					o.target = x.target
				break
	return n

def defstop(symbol, price=None):
	"""the points of the stop of a trade of symbol (or instrument) entered
	at price that has none known: DEFSTOPS, or DEFRISK of its price
	(two figures); None without either"""
	r = root(symbol)
	if r in DEFSTOPS:
		return float(DEFSTOPS[r])
	if not price:
		return None
	x = abs(price) * DEFRISK
	return float(f"{x:.2g}")

FIELDS = ("number", "symbol", "dir", "at", "price", "size", "exitat", "exitprice", "pnl", "commission",
	"stop", "target", "source", "type", "order", "stopfrom")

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
	kw["order"], kw["stopfrom"] = kw["order"] or "", kw["stopfrom"] or ""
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
		if stopok(o, o.stop):
			t.stop = round(o.dir * (o.price - o.stop), 6)
		elif t.out >= 0:	# a win with no stop known: the usual one (DayJournal
			t.stop = defstop(o.symbol, o.price) or 0.0	# places it past the worst price, if further)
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
	if o.stopfrom == "last":	# the stop it had at the end: it may not be the one it was entered with
		t.notes = t.notes[:-1] + ", last stop)"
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
	if not args:
		print("usage: tvops.py operations.csv [activity.csv | Orders.csv]...", file=sys.stderr)
		return 2
	gs = groups(args)
	if not gs:
		print("tvops: no list of trades", file=sys.stderr)
		return 1
	ops, bad, _ = readall(gs[0])
	for o in ops:
		print(f"{o.number:4d} {root(o.symbol):6s} {'Long ' if o.dir > 0 else 'Short'} {o.at:%Y-%m-%d %H:%M} {o.price:10.2f}"
			+ (f" -> {o.exitat:%H:%M} {o.exitprice:10.2f} {o.points():+8.2f} pts" if o.exitprice is not None else "   open")
			+ (f" {o.pnl:+9.2f}" if o.pnl is not None else "")
			+ (f"  stop {o.stop:g}" + (f" ({o.stopfrom})" if o.stopfrom else "") if o.stop is not None else "") + (f"  target {o.target:g}" if o.target is not None else ""))
	for b in bad:
		print(b, file=sys.stderr)
	return 0

if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
