#
# data classes
#
from dataclasses import dataclass, field
from datetime import date, time, datetime
from typing import Optional, Set, List
from enum import Enum, IntEnum
import os
import tempfile
import difflib
import re
import sys
import shutil
from csv_mapper import load_objects_from_csv, write_objects_to_csv, object_rows

from util.upath import samepath, showpath
from newdata import NEWACCOUNT, NEWCURRENCIES, NEWFEATURES, NEWINSTRUMENTS, NEWSETUPS, NEWTRADES

UDIRS = ("/u", "~/u")	# where the trade directory is, when there is one

def documents() -> str:
	"""the user's documents directory for this system (~/Documents on macOS,
	the Documents folder on Windows, the XDG one on Linux)"""
	from PySide6.QtCore import QStandardPaths
	return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) \
		or os.path.expanduser("~")

def tradedirs() -> list[str]:
	"""where roadbooks are kept: /u/trade, or ~/u/trade, and when there is
	no u directory, trade in the documents directory and the documents
	directory itself"""
	for u in map(os.path.expanduser, UDIRS):
		if os.path.isdir(u):
			return [os.path.join(u, "trade")]
	return [os.path.join(documents(), "trade"), documents()]

def tradedir() -> str:
	"""the directory to start in when choosing a roadbook"""
	for d in tradedirs():
		if os.path.isdir(d):
			return d
	return documents()

ACCOUNTFILE = "account.csv"
SETUPSFILE = "setups.csv"
TRADESFILE = "trades.csv"
CURRENCIESFILE = "divisas.csv"
FEATURESFILE = "features.csv"
INSTRUMENTSFILE = "activos.csv"
GRAPHSDIR = "diarygraphs"
VERSION = 2.0
BCK = "~"

def graphindex(path: str) -> int:
	"""n for a graph named like trade12dax.n.png, 0 for any other name"""
	m = re.search(r"\.(\d+)\.png$", path, re.IGNORECASE)
	return int(m.group(1)) if m else 0

def inside(p: str, d: str) -> bool:
	"""whether path p is d or inside directory d, symbolic links resolved"""
	rp, rd = os.path.realpath(p), os.path.realpath(d)
	return rp == rd or rp.startswith(rd.rstrip(os.sep) + os.sep)

def relto(p: str, d: str) -> str:
	"""p as stored in the roadbook at d: relative to d when it is inside it,
	so the roadbook keeps working when moved; as it is otherwise"""
	if not p or not d or not os.path.isabs(p) or not inside(p, d):
		return p
	return os.path.relpath(os.path.realpath(p), os.path.realpath(d))

def absto(p: str, d: str) -> str:
	"""p as stored in the roadbook at d made a full path: relative ones are
	relative to d; full ones (older roadbooks) are kept"""
	if not p or not d or os.path.isabs(p):
		return p
	return os.path.normpath(os.path.join(d, p))

def canonlist(l):
	"""graphs in their right order: the primary one first.
	Roadbooks saved by older versions have the list sorted by name,
	which puts trade12dax.1.png before trade12dax.png; fix that order.
	Lists not sorted by name were saved in the right order already."""
	if len(l) <= 1 or l != sorted(l):
		return l
	return sorted(l, key=graphindex)

class Dir(Enum):
	Long = "Long"
	Short = "Short"

class Result(IntEnum):
	OK = 1
	KO = -1
	Neutral = 0

class WDay(IntEnum):
	Mon = 0
	Tue = 1
	Wed = 2
	Thu = 3
	Fry = 4
	Sat = 5
	Sun = 6

@dataclass
class Account:
	account: float = 10000
	neutral: float = 10
	fixed: bool = True
	copygraphs: bool = True
	version: float = VERSION

@dataclass
class Setup:
	setup: str = ""
	descr: str = ""

def setupexample():
	return Setup("ApoyoH4 Aper", "apoyo pero antes de GL y con cota cerca")

SIMILARLEN = 5	# shorter names are suggested only when found as they are
SIMILAR = 0.8	# how alike a word read from a capture and a feature name must be to suggest it

@dataclass
class Feature:
	feature: str = ""
	descr: str = ""
	setups: Optional[Set[str]] = field(default_factory= set)
	aka: Optional[List[str]] = field(default_factory= list)	# other names for it

def featureexample():
	return Feature("ApoyoH4 Aper", "apoyo pero antes de GL y con cota cerca",
                   {"ApoyoH4 Aper", "ApoyoH4 Aper", "ApoyoH4 Aper"}, ["Apoyo H4", "H4 Aper"])

@dataclass
class Currency:
	name: str = "EUR"
	forex: Optional[str] = ""
	euros2: Optional[float] = 1.0

EURNAMES = ("EUR", "EURO", "EUROS")

def toeuros(c, find=None, depth=0) -> float:
	"""what one unit of currency c is in euros. euros2 is the rate of its
	forex pair, BASEQUOTE, quote units per base unit: EUR/USD 1.17 is
	dollars per euro, so a dollar is 1/1.17 euros; GBPSEK 10.92 is crowns
	per pound, so a crown is 1/10.92 pounds, and find (a name -> Currency
	lookup) gives the pound in euros. Without a pair, euros2 is the value
	in euros."""
	if c is None or not c.euros2 or c.name.upper() in EURNAMES:
		return 1.0
	def unit(name):	# one unit of the currency named, in euros
		if name in EURNAMES:
			return 1.0
		o = find(name) if find is not None and depth < 3 else None
		return toeuros(o, find, depth + 1) if o is not None else None
	fx = re.sub(r"[^A-Z]", "", (c.forex or "").upper())
	name = c.name.upper()
	if len(fx) == 6 and fx.endswith(name):	# EURUSD for USD: per euro
		v = unit(fx[:3])
		return (v if v is not None else 1.0) / c.euros2
	if len(fx) == 6 and fx.startswith(name):	# USDEUR for USD: in euros
		v = unit(fx[3:])
		return c.euros2 * (v if v is not None else 1.0)
	return c.euros2

RATESURL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

def parserates(xml: str) -> tuple[str, dict[str, float]]:
	"""the date and the rates (units per euro, by currency) of the ECB's
	daily reference rates"""
	day = re.search(r"time=['\"]([\d-]+)['\"]", xml)
	rates = {c: float(r) for c, r in re.findall(r"currency=['\"](\w+)['\"]\s+rate=['\"]([\d.]+)['\"]", xml)}
	return (day.group(1) if day else ""), rates

def fetchrates(url=RATESURL, timeout=15) -> tuple[str, dict[str, float]]:
	"""the euro's reference rates of today from the ECB, as parserates"""
	import ssl
	import urllib.request
	try:
		import certifi	# the built app may not find the system's certificates
		ctx = ssl.create_default_context(cafile=certifi.where())
	except ImportError:
		ctx = ssl.create_default_context()
	req = urllib.request.Request(url, headers={"User-Agent": "RoadBook"})
	with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
		return parserates(r.read().decode("utf-8", "replace"))

def pairrate(c, rates) -> float|None:
	"""the rate for currency c as its euros2 is read (see toeuros), from the
	euro's rates; None when one of its currencies has no rate"""
	def per(n):	# units of n per euro
		return 1.0 if n in EURNAMES else rates.get(n)
	fx = re.sub(r"[^A-Z]", "", (c.forex or "").upper())
	if len(fx) == 6:
		b, q = per(fx[:3]), per(fx[3:])	# quote units per base unit
		return q / b if b and q else None
	n = per(c.name.upper())
	return 1 / n if n else None	# no pair: its value in euros

def currencyexample():
	return Currency("EUROS", "EURUSD", 43234.3)

# the aka expressions for instruments that have none: how the charts
# (TradingView, PRT...) name them
DEFAULTAKA = {
	"NASDAQ": ["*nasdaq*", "*nasdax*", "MNQ*", "NQ*", "NNQ*", "NAS 100*", "US 100*", "USTEC*"],
	"DAX": ["DAX*", "FDAX*", "FDXM*", "FDXS*", "GER 40*", "DE 40*", "GERMANY 40*", "ALEMANIA 40*"],
	"SP500": ["SPTRD", "*S&P 500*", "SP 500*", "US 500*", "SPX*",
		"ES1!", "ESH2*", "ESM2*", "ESU2*", "ESZ2*", "MES1!", "MESH2*", "MESM2*", "MESU2*", "MESZ2*"],
}

@dataclass
class Instrument:
	instrument: str = ""
	aka: Optional[List[str]] = field(default_factory= list)	# expressions for its other names
	currency: Optional[str] = ""
	pipmoney: Optional[float] = 1.0
	pip: Optional[float] = 1.0
	stoppips: Optional[float] = 0
	scale: Optional[float] = 0
	diary: Optional[float] = 0
	candleh4: Optional[float] = 0
	candle144: Optional[float] = 0
	spread: Optional[float] = 0
	sreadpm: Optional[float] = 0

def instrumentexample():
	return Instrument("NASDAQ", ["*nasdaq*", "MNQ*", "NQ*"], "EURUSD", 1.0, 0.0001, 144.3, 240000,
		243.4, 354.4, 354.4,  432, 432)

# a #tag in the notes of a trade: # and a word, which may have - in it
TAGRE = r"(?<![\w&])#(\w[\w-]*)"

TRADEVIEWORDER = ["trade", "type", "instrument", "setup", "dir", "out", "datein", "timein",
	"timeout", "lots", "euros", "notes", "has", "tags"]	#
TRADEVIEWRDONLY = ["trade"]

# old version of data
@dataclass
class Trade1:
	trade: int = 0
	instrument: str = ""
	setup: Optional[str] = None
	datein: date = field(default_factory= date.today)
	dir: Dir = Dir.Long
	lots: float = 1
	timein: time = None
	timeout: Optional[time] = None
	ptsin: Optional[float] = 0
	ptsout: Optional[float] = 0
	sysout: Optional[float] = 0
	ptsstop: Optional[float] = 0
	euros: Optional[float] = 0.0
	eurstop: Optional[float] = 0.0
	graf: Optional[str] = ""
	notes: Optional[str] = ""
	mistakes: Optional[str] = ""
	has: Optional[Set[str]] = field(default_factory= set)
	pts: Optional[float] = 0.0

	def points(self):
		if self.dir == Dir.Long:
			return self.ptsout - self.ptsin
		return self.ptsin - self.ptsout

@dataclass
class Trade:
	trade: int = 0
	instrument: str = ""
	setup: Optional[str] = None
	datein: date = field(default_factory= date.today)
	dir: Dir = Dir.Long
	lots: float = 1
	timein: time = None
	timeout: Optional[time] = None
	tp: float =  0.0
	stop: float  = 0.0
	out: float  = 0.0
	euros: Optional[float] = 0.0
	graf: Optional[List[str]] = field(default_factory=list)
	notes: Optional[str] = ""
	has: Optional[Set[str]] = field(default_factory= set)
	# its prices, when known (see djdata.py): optional, after the columns
	# older roadbooks have, which still load without them
	pricein: Optional[float] = None
	pricestop: Optional[float] = None
	pricetp: Optional[float] = None
	priceout: Optional[float] = None
	# D demo, R real, B backtest... (see query.tradetypes); old ones are D
	type: str = "D"
	# words to search and filter by, besides the features and #tags in the notes
	tags: Optional[Set[str]] = field(default_factory= set)

	@staticmethod
	def old2new(t1):
		if t1.pts is None or t1.pts == 0.0:
			t1.pts = t1.points()
		t = Trade()
		t.trade = t1.trade
		t.instrument = t1.instrument
		t.setup = t1.setup
		t.datein = t1.datein
		t.dir = t1.dir
		t.lots = t1.lots
		t.timein = t1.timein
		t.timeout = t1.timeout
		t.euros = t1.euros
		if t1.graf is None or t1.graf == "":
			t.graf = []
		else:
			t.graf = [t1.graf]
		t.notes = t1.notes
		if t1.mistakes is not None and len(t1.mistakes) > 0:
			t.notes = f"{t.notes}. errs: {t1.mistakes}"
		t.has = t1.has
		if t.dir == Dir.Long:
			if t1.ptsout < t1.ptsin:
				t.tp = 0.0
			else:
				t.tp = t1.ptsout - t1.ptsin
			if t1.ptsstop > t1.ptsin:
				t.stop = 0
			else:
				t.stop = t1.ptsin - t1.ptsstop
		else:
			if t1.ptsout > t1.ptsin:
				t.tp = 0.0
			else:
				t.tp = abs(t1.ptsout - t1.ptsin)
			if t1.ptsstop < t1.ptsin:
				t.stop = 0
			else:
				t.stop = abs(t1.ptsin - t1.ptsstop)
		t.out = t1.points()
		return t

	def copy_from(self, o):
		"""swallow copy"""
		self.trade = o.trade
		self.instrument = o.instrument
		self.setup = o.setup
		self.datein = o.datein
		self.dir = o.dir
		self.lots = o.lots
		self.timein = o.timein
		self.timeout = o.timeout
		self.tp = o.tp
		self.stop = o.stop
		self.out = o.out
		self.euros = o.euros
		self.graf = o.graf
		self.notes = o.notes
		self.has = o.has
		self.pricein = o.pricein
		self.pricestop = o.pricestop
		self.pricetp = o.pricetp
		self.priceout = o.priceout
		self.type = o.type
		self.tags = set(o.tags or ())

	def __post_init__(self):
		self.rb = None
	def inval(self)-> None:
		pass

	def setdefaults(self):
		if self.lots == 0 or self.lots is None:
			self.lots = 1
		if self.euros == 0 or self.euros is None:
			self.euros = self.eurosfor()	# was lots * out, without the money per point
		if self.instrument == "":
			self.instrument = "DAX"
		if self.graf is None:
			self.graf = []
		if self.has is None:
			self.has = set()
		if self.tags is None:
			self.tags = set()
		if len(self.graf) > 1:
			self.graf = canonlist(self.graf)
	def hour(self) -> int:
		return self.timein.hour if self.timein else 0

	def year(self) -> int:
		return self.datein.year
	def month(self) -> int:
		return self.datein.month
	def day(self) -> int:
		return self.datein.day
	def week(self) -> int:
		dt = datetime(self.datein.year, self.datein.month, self.datein.day)
		ic = dt.isocalendar()
		return ic[1]
	def dayofweek(self) -> WDay:
		dt = datetime(self.datein.year, self.datein.month, self.datein.day)
		ic = dt.isocalendar()
		return WDay(ic.weekday-1)
	def points(self) -> float:
		return self.out
	def stoppoints(self) -> float:
		return self.stop

	def result(self, neutral: float = 0) -> Result:
		if neutral == 0 and self.rb and self.rb.account:
			neutral = self.rb.account.neutral
		pt = self.euros if self.euros != 0 else self.points()
		if pt > neutral:
			return Result.OK
		if pt < -neutral:
			return Result.KO
		return Result.Neutral

	def isOK(self) -> bool:
		return self.result() == Result.OK
	def isKO(self) -> bool:
		return self.result() == Result.KO

	def instr(self) -> Instrument|None:
		if self.instrument is None or self.instrument == "":
			return None
		if self.rb is None:
			raise RuntimeError("roadbook not set in trade")
		return self.rb.findInstrument(self.instrument)

	def ptsnorm(self, pts = None) -> float:
		"""points normalized by scale"""
		if pts is None:
			pts = self.points()
		i = self.instr()
		if i is None:
			return pts
		if i.scale == 0:
			return pts
		return pts * 260000 / i.scale

	def currency(self) -> Currency|None:
		i = self.instr()
		if i is None:
			return None
		return self.rb.findCurrency(i.currency)

	def ptseuros(self, pts = None) -> float:
		"""the money result in euros: the one given, else computed (see eurosfor)"""
		if self.euros != 0:
			return self.euros
		return self.eurosfor(pts)

	def eurosfor(self, pts = None) -> float:
		"""the result in euros for pts (the trade's points by default): the
		points times the size times the instrument's money per point
		(pipmoney, $2 per point for the micro Nasdaq), converted to euros
		with its currency"""
		if pts is None:
			pts = self.points()
		mult = 1.0
		i = self.instr() if self.rb is not None else None
		if i is not None and i.pipmoney:
			mult = i.pipmoney
		money = pts * (self.lots or 1) * mult
		c = self.currency() if i is not None else None
		return round(money * toeuros(c, self.rb.findCurrency if self.rb else None), 2)

	def hasfeature(self, name) -> bool:
		return self.has is not None and name in self.has

	def notetags(self) -> list[str]:
		"""the #tags written in its notes, without the #"""
		return re.findall(TAGRE, self.notes or "")

	def alltags(self) -> list[str]:
		"""its tags: those of its tags column and the #tags of its notes"""
		return sorted(self.tags or ()) + self.notetags()

	def checkOut(self) -> str|None:
		t = self
		if t.instrument is None or t.instrument == "":
			return "no instrument"
		if t.setup is None or t.setup == "":
			return "no setup"
		if t.lots <= 0.0:
			return "bad size in lots"
		if t.tp <= 0.0 or t.tp > 1000:
			return "bad TP"
		if t.stop <= 0.0 or t.stop > 1000:
			return "bad stop"
		if t.out > 1000:
			return "bad out"
		return None

def tradeexample():
	t = time(15,30)
	to = time(15,30)
	return Trade(100, "NASDAQ", "ApoyoH4 Aper", date.today(), Dir.Short, 1.0,
		t, to, 100, 20, -20, -30,
		"/path/to/plot", "apoyo 4H, sin muros, fuerza, sem flojo. 1H sin fuerza: no reentrar",
		{"Apertura","Apoyo D","Apoyo4H","Desp.Corr","Pullback", "Sin Muros;Willy OK"})

@dataclass
class Table:
	"""one CSV file of a roadbook, loaded into the RoadBook attribute attr"""
	attr: str
	file: str
	cls: type
	key: object	# sort key used on load
	renames: Optional[dict] = None	# CSV header names that differ from field names
	name: object = None	# the name of a row; rows without one are dropped on load and save

def blank(x) -> bool:
	return x is None or str(x).strip() == ""

# in load order: instruments refer to currencies and trades to everything else
TABLES = [
	Table("currencies", CURRENCIESFILE, Currency, lambda c: c.name or "", name=lambda c: c.name),
	Table("instruments", INSTRUMENTSFILE, Instrument, lambda i: (i.instrument or "").lower(), name=lambda i: i.instrument),
	Table("setups", SETUPSFILE, Setup, lambda s: (s.setup or "").lower(), name=lambda s: s.setup),
	Table("features", FEATURESFILE, Feature, lambda f: (f.feature or "").lower(), name=lambda f: f.feature),
	Table("trades", TRADESFILE, Trade, lambda t: t.datein, {"datein": "date", "has": "with"}),
]

def syncfile(path: str) -> None:
	"""make sure what was written to file (or the names in folder) path is
	on the disk, not just in the system's buffers"""
	try:
		fd = os.open(path, os.O_RDONLY)
	except OSError:
		return
	try:
		os.fsync(fd)
	except OSError:
		pass	# folders can't be synced on some systems
	finally:
		os.close(fd)

def safecopy(src: str, dst: str) -> bool:
	"""whether dst, a copy of src, is on disk with the same bytes"""
	import filecmp
	try:
		return (os.path.isfile(dst) and os.path.getsize(dst) > 0
			and os.path.realpath(src) != os.path.realpath(dst) and filecmp.cmp(src, dst, shallow=False))
	except OSError:
		return False

def totrash(path: str) -> bool:
	"""move the file at path to the Trash (Recycle Bin); whether it went"""
	from PySide6.QtCore import QFile
	def move():
		ok = QFile.moveToTrash(path)
		return ok[0] if isinstance(ok, tuple) else bool(ok)
	if move():
		return True
	if sys.platform.startswith("linux"):	# Qt doesn't make the folder the trash goes in
		data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
		try:
			os.makedirs(data, exist_ok=True)
		except OSError:
			return False
		return move()
	return False

def copyfile(src: str, dst: str) -> None:
	"""copy src to dst, saying on stderr when it can't (none yet is fine)"""
	try:
		shutil.copyfile(src, dst)
	except FileNotFoundError:
		pass
	except OSError as e:
		print(f"rb: can't copy {src} to {dst}: {e}", file=sys.stderr)

class RoadBook:
	def __init__(self, trades = None, instrs = None,
			setups = None, features = None, currencies = None):
		if trades is None:
			trades = []
		if instrs is None:
			instrs = []
		if setups is None:
			setups = []
		if features is None:
			features = []
		if currencies is None:
			currencies = []
		self.trades = trades
		self.listfilter = None	# fn(trades) -> those listed; None lists them all (see listedtrades)
		self.listed = None	# the ids of the trades listed, with a filter (see setfilter)
		self.instruments = instrs
		self.setups = setups
		self.features = features
		self.currencies = currencies
		self.account = Account()
		self.dir = None
		self.savingto = False	# saving as another roadbook (see save)
		self.maxid = 0
		self._defaults()
		self.marksaved()

	# dirty: whether there are unsaved changes. Code sets it to True
	# when something may have changed; reading it compares the roadbook
	# with what was last loaded or saved (see changes), so a trade
	# edited and left as it was does not count as a change.
	@property
	def dirty(self) -> bool:
		if self._dirty and not self.changes():
			self._dirty = False
		return self._dirty

	@dirty.setter
	def dirty(self, v: bool) -> None:
		self._dirty = bool(v)
		if not v:
			self.marksaved()

	def marksaved(self) -> None:
		"""take the roadbook as it is now as the one on disk"""
		self._dirty = False
		self.saved = self.snapshot()

	@staticmethod
	def rowname(tbl: "Table", o) -> str:
		"""how a row of tbl is called in the list of changes"""
		if tbl.attr != "trades":
			return f"{tbl.cls.__name__.lower()} {tbl.name(o)}"
		return RoadBook.tradename(o)

	@staticmethod
	def tradename(t) -> str:
		d = t.datein.isoformat() if isinstance(t.datein, date) else t.datein
		return f"trade {t.trade} ({d} {t.instrument})"

	def snapshot(self) -> dict[str, dict[str, dict]]:
		"""the roadbook as saved: for each table (and the account),
		its rows by name, each the field values written"""
		snap = {}
		rows = object_rows([self.account], Account)
		snap["account"] = {"account": rows[0]}
		for tbl in TABLES:
			objs = self.named(tbl, getattr(self, tbl.attr))
			byname = {}
			for o, r in zip(objs, object_rows(objs, tbl.cls)):
				n = self.rowname(tbl, o)
				k, i = n, 1
				while k in byname:	# the same name twice
					i += 1
					k = f"{n} #{i}"
				byname[k] = r
			snap[tbl.attr] = byname
		return snap

	def changes(self) -> list[str]:
		"""what is not saved, one line per row added, removed or changed"""
		out = []
		now = self.snapshot()
		for part, rows in now.items():
			old = self.saved.get(part, {})
			for n, r in rows.items():
				if n not in old:
					out.append(f"added {n}")
					continue
				o = old[n]
				fs = [f for f in r if r[f] != o.get(f)]
				if fs:
					out.append(f"changed {n}: " + ", ".join(self.fieldchange(f, o.get(f), r[f]) for f in fs))
			for n in old:
				if n not in rows:
					out.append(f"removed {n}")
		return out

	@staticmethod
	def fieldchange(f, old, new) -> str:
		def short(v):
			v = v or "(none)"
			return v if len(v) <= 30 else v[:27] + "..."
		return f"{f} {short(old)} → {short(new)}"

	def nextId(self):
		return self.maxid+1


	def findInstrument(self, name):
		"""the instrument called name (ignoring case), or else the first one with an aka
		expression that matches name (see akapattern)"""
		for i in self.instruments:
			if i.instrument == name:
				return i
		if not name:
			return None
		for i in self.instruments:
			if i.instrument.lower() == name.lower():
				return i
		for i, pat in self.instrumentpatterns(names=False):
			if pat.search(name):
				return i
		return None

	def instrumentname(self, name):
		"""the name of the instrument name stands for: SPTRD or ESZ2025 give
		SP500 when its aka has SPTRD and ESZ*. Unknown names stay as they are."""
		i = self.findInstrument(name)
		return i.instrument if i is not None else name

	@staticmethod
	def akapattern(expr) -> str:
		"""regex for an aka expression of an instrument, matched ignoring
		case: *X* means a word that has X, X* one that starts with X, *X one
		that ends with X and X the word X. A space matches spaces or none,
		so GER 40 matches GER40 too."""
		parts = [re.escape(x) for x in expr.strip().split("*")]
		p = r"\S*".join(parts)
		p = re.sub(r"(\\ )+", r"\\s*", p)	# re.escape turns a space into "\ "
		if not expr.strip().startswith("*"):
			p = r"(?<!\w)" + p
		if not expr.strip().endswith("*"):
			p += r"(?!\w)"
		return p

	def instrumentpatterns(self, names=True) -> list:
		"""(instrument, regex) to look for each instrument in a text, as its
		aka expressions say, and, with names, as its name, as a word"""
		pats = []
		for i in self.instruments:
			aka = i.aka.split(";") if isinstance(i.aka, str) else (i.aka or [])
			exprs = [x for x in aka if x and x.strip()]
			if names and i.instrument:
				exprs = [i.instrument] + exprs
			if exprs:
				alts = "|".join(self.akapattern(x) for x in exprs)
				pats.append((i, re.compile(alts, re.IGNORECASE)))
		return pats
	def findSetup(self, name):
		for s in self.setups:
			if s.setup == name:
				return s
		return None
	def findFeature(self, name):
		for f in self.features:
			if f.feature == name:
				return f
		return None
	def listedtrades(self):
		"""the trades shown, in the order of trades: those the filter
		listed when set, and those added since. A trade edited stays
		listed (or not) until the filter is set again, so it does not
		vanish under the mouse; one deleted is gone"""
		if self.listed is None:
			return self.trades
		return [t for t in self.trades if id(t) in self.listed]

	def setfilter(self, fn):
		"""list only the trades fn(trades) returns (None: all of them)"""
		self.listfilter = fn
		self.listed = None if fn is None else {id(t) for t in fn(self.trades)}

	def addtrade(self, t):
		"""t into the roadbook, numbered if it has no number yet, and
		listed whatever the filter says. Every trade added comes in here"""
		if not t.trade or t.trade <= 0:
			t.trade = self.nextId()
		self.defaultsfortrade(t)
		self.trades.append(t)
		if self.listed is not None:
			self.listed.add(id(t))
		self.dirty = True
		return t

	def deltrade(self, t):
		"""t out of the roadbook. Every trade deleted goes out here"""
		self.trades[:] = [x for x in self.trades if x is not t]
		if self.listed is not None:
			self.listed.discard(id(t))	# its id may be another's later
		self.dirty = True

	@staticmethod
	def clearfeatures(trades) -> int:
		"""remove the features of trades; returns how many trades had some"""
		n = 0
		for t in trades:
			if t.has:
				n += 1
			t.has = set()
		return n

	@staticmethod
	def namepattern(name, wild=False) -> str:
		"""regex for a feature name in the notes: a final lowercase "s" is
		optional, so EQL matches EQLs and EQLs matches EQL. With wild, a "*"
		matches any run of word characters (EQ* matches EQL and EQH)."""
		if name.endswith("s") and len(name) > 1:
			name = name[:-1]
		if wild:
			p = r"\w*".join(re.escape(x) for x in name.split("*"))
		else:
			p = re.escape(name)
		if not (wild and name.endswith("*")):
			p += "(?-i:s)?"
		return p

	def featurepatterns(self) -> list:
		"""(feature, regex) for each feature, to look for its name and aka
		names as words, ignoring case (see namepattern)"""
		pats = []
		for f in self.features:
			names = [f.feature] + list(f.aka or [])
			alts = "|".join(self.namepattern(n.strip(), wild=i > 0)
				for i, n in enumerate(names) if n and n.strip())
			if alts:
				# whole words, also for names that start or end with a non word char
				pats.append((f, re.compile(rf"(?<!\w)(?:{alts})(?!\w)", re.IGNORECASE)))
		return pats

	def featuresin(self, notes, setup, pats=None) -> set[str]:
		"""the features named in notes, as AutoFeatures finds them, leaving
		out the ones for other setups than setup"""
		found = set()
		if not notes:
			return found
		for f, pat in pats if pats is not None else self.featurepatterns():
			if f.setups and setup not in f.setups:
				continue
			if pat.search(notes):
				found.add(f.feature)
		return found

	def ocrtags(self, texts, setup) -> list[tuple[str, str, list[str]]]:
		"""the words in texts (read from a capture) that name a feature, or
		look like its name or aka names, as (tag, feature, words read) in the
		order found. The words that look like the same feature (London,
		Londont, Londdn) make one tag: the word most like its name.
		Features for other setups than setup are left out."""
		feats = [(f, pat) for f, pat in self.featurepatterns() if not f.setups or setup in f.setups]
		found = {}	# feature -> [(how alike, word)], in the order found
		def add(word, f, alike):
			word = word.strip()
			if word and word not in (w for _, w in found.get(f.feature, [])):
				found.setdefault(f.feature, []).append((alike, word))
		for text in texts or []:
			words = re.findall(r"[^\W\d_]\w*(?:[.+-]\w+)*", text)
			for f, pat in feats:
				for m in pat.finditer(text):
					add(m.group(0), f, 1.0)
				for name in [f.feature] + list(f.aka or []):
					name = (name or "").strip().lower()
					if len(name) < SIMILARLEN or "*" in name:
						continue	# short names only as they are: FVG is not IFVG
					n = len(name.split())
					for i in range(len(words) - n + 1):
						w = " ".join(words[i:i + n])
						alike = difflib.SequenceMatcher(None, w.lower(), name).ratio()
						if len(w) >= 3 and alike >= SIMILAR:
							add(w, f, alike)
		tags = []
		for feat, ws in found.items():
			best = max(ws, key=lambda x: x[0])[1]	# the first of the most alike
			tags.append((best, feat, [w for _, w in ws]))
		return tags

	def updaterates(self, rates) -> tuple[list[str], list[str]]:
		"""set the rates of the currencies from the euro's rates; returns the
		names updated and the ones with no rate"""
		done, missing = [], []
		for c in self.currencies:
			if c.name.upper() in EURNAMES:
				continue
			r = pairrate(c, rates)
			if r is None:
				missing.append(c.name)
				continue
			r = round(r, 6 if r < 0.01 else 4)
			if r != c.euros2:
				c.euros2 = r
				self.dirty = True
			done.append(c.name)
		return done, missing

	def recomputeeuros(self, trades) -> int:
		"""set the euros of trades from their points, size and instrument
		(see Trade.eurosfor); returns how many changed"""
		n = 0
		for t in trades:
			e = t.eurosfor()
			if e != t.euros:
				t.euros = e
				n += 1
		if n:
			self.dirty = True
		return n

	def autofeatures(self, trades) -> tuple[int, int]:
		"""add to each trade the features whose name or aka names appear
		as words in its notes, ignoring case (see namepattern). Features for other setups
		are not added. Returns how many features were added, to how many trades."""
		pats = self.featurepatterns()
		nfeat = ntrades = 0
		for t in trades:
			new = self.featuresin(t.notes, t.setup, pats) - set(t.has or [])
			if new:
				if t.has is None:
					t.has = set()
				t.has |= new
				nfeat += len(new)
				ntrades += 1
		return nfeat, ntrades

	def findCurrency(self, name):
		for c in self.currencies:
			if c.name == name:
				return c
		return None

	def instrumentNames(self):
		return [i.instrument for i in self.instruments]

	def setupNames(self):
		return [s.setup for s in self.setups]

	def tagNames(self):
		"""the #tags written in the notes of the trades, sorted, ignoring case"""
		seen = {}
		for t in self.trades:
			for x in t.alltags():
				seen.setdefault(x.casefold(), x)
		return sorted(seen.values(), key=str.casefold)

	def featureNames(self, setup=None):
		if setup is None:
			return [f.feature for f in self.features]
		rr = []
		for f in self.features:
			if f.setups is None or len(f.setups) == 0 or setup in f.setups:
				rr.append(f.feature)
		return rr
	def setupUsed(self, name):
		for t in self.trades:
			if t.setup == name:
				return True
		for f in self.features:
			if f.setups and name in f.setups:
				return True
		return False
	def instrumentUsed(self, name):
		for t in self.trades:
			if t.instrument == name:
				return True
		return False
	def featureUsed(self, name):
		for t in self.trades:
			if t.has is not None and name in t.has:
				return True
		return False

	def _defaults(self) -> None:
		"""add default instr/setup/feature/currency for missing ones"""
		self.defaultsforfeatures()
		self.defaultsforinstruments()
		self.defaultsfortrades()


	def reninstrument(self, oname: str, nname: str) -> None:
		"""rename and update all data"""
		for t in self.trades:
			if t.instrument == oname:
				t.instrument = nname
		i = self.findInstrument(oname)
		if i is not None:
			i.instrument = nname
	def rencurrency(self, oname: str, nname: str) -> None:
		"""rename and update all data"""
		for i in self.instruments:
			if i.currency == oname:
				i.currency = nname
		c = self.findCurrency(oname)
		if c is not None:
			c.name = nname

	def rensetup(self, oname: str, nname: str) -> None:
		"""rename and update all data"""
		for t in self.trades:
			if t.setup == oname:
				t.setup = nname
		for f in self.features:
			if f.setups is None:
				f.setups = set([])
			if oname in f.setups:
				f.setups.remove(oname)
				f.setups.add(nname)
		s = self.findSetup(oname)
		if s is not None:
			s.setup = nname

	def renfeature(self, oname: str, nname: str) -> None:
		"""rename and update all data"""
		for t in self.trades:
			if t.has is None:
				t.has = set({})
			if oname in t.has:
				t.has.remove(oname)
				t.has.add(nname)
		f = self.findFeature(oname)
		if f is not None:
			f.feature = nname

	def defaultsforfeatures(self) -> None:
		for f in self.features:
			# files without the column, or with an empty cell, give None
			if f.setups is None:
				f.setups = set()
			f.setups = {s for s in f.setups if not blank(s)}
			if f.aka is None:
				f.aka = []
			self.defaultsetups(f.setups)


	def defaultsforinstruments(self) -> None:
		for i in self.instruments:
			self.defaultcurrency(i.currency)
			if i.aka is None:
				i.aka = []
			elif isinstance(i.aka, str):
				i.aka = i.aka.split(";")
			# old files had the name itself, or nothing, as its aka
			i.aka = [x for x in i.aka if x.strip() and x.strip() != i.instrument]
			if not i.aka and i.instrument in DEFAULTAKA:
				i.aka = list(DEFAULTAKA[i.instrument])
			if i.pipmoney is None:
				i.pipmoney = 1.0
				if i.instrument == "NASDAQ":
					i.pipmoney = 2.0

	def defaultsfortrade(self, t):
			t.rb = self
			t.setdefaults()
			t.instrument = self.instrumentname(t.instrument)
			self.defaultinstr(t.instrument)
			self.defaultsetup(t.setup)
			#self.defaultfeatures(t.has, t.setup)
			if t.trade > self.maxid:
				self.maxid = t.trade

	def defaultsfortrades(self) -> None:
		for t in self.trades:
			self.defaultsfortrade(t)

	def defaultinstr(self, name: str) -> None:
		"""add a default for instrument name if not there"""
		if name is None or name == "":
			return
		ni = self.findInstrument(name)
		if ni is None:
			ni = Instrument(name)
			self.instruments.append(ni)

	def defaultsetups(self, setups: set[str]) ->None:
		"""add a default setup for names in setups if not there"""
		if setups is None:
			return
		for s in setups:
			self.defaultsetup(s)

	def defaultsetup(self, name: str) -> None:
		"""add a default for setup name if not there"""
		if name is None or name == "":
			return
		ns = self.findSetup(name)
		if ns is None:
			ns = Setup(name)
			self.setups.append(ns)

	def defaultcurrency(self, name: str) -> None:
		"""add a default for currency name if not there"""
		if name is None or name == "":
			return
		nc = self.findCurrency(name)
		if nc is None:
			nc = Currency(name)
			self.currencies.append(nc)

	def defaultfeatures(self, feats: set[str], setup: str = None) -> None:
		"""add a default for features in feats if not there"""
		if feats is None:
			return
		for k in feats:
			self.defaultfeature(k, setup)

	def defaultfeature(self, name: str, setup: str =  None) ->None:
		"""add a default for feature  if not there"""
		if name is None or name == "":
			return
		nf = self.findFeature(name)
		if nf is None:
			nf = Feature(name)
			self.features.append(nf)
			if setup is not None and setup != "":
				if nf.setups is None:
					nf.setups = set([])
				if not setup in nf.setups:
					nf.setups.add(setup)
			#self.defaultsetup(setup)


	def load(self, dirpath: str = None) -> list[dict]:
		"""load files from dir and return a list of errors.
		each error is a dict with 'file', 'row', 'errors', and 'data'
		"""
		if dirpath is None:
			dirpath = self.dir
		if dirpath is None:
			raise ValueError("no directory set")
		self.dir = showpath(dirpath)	# /u/... rather than $HOME/u/..., as shown
		errs = self.loadaccount()
		for tbl in TABLES:
			errs += self.loadtable(tbl)
		self.marksaved()
		return errs


	def save(self, dirpath: str = None, filtered=False) -> None:
		"""save files at dir, create it when it does not exist. filtered
		saves only the trades listed, and only as another roadbook: over
		its own folder it would lose the rest"""
		savingas = dirpath is not None and self.dir is not None and not samepath(dirpath, self.dir)
		filtered = filtered and savingas
		if dirpath is None:
			dirpath = self.dir
		if dirpath is None:
			raise ValueError("no directory set")
		if self.dir is None:
			self.dir = dirpath
		saved = self.dir
		self.dir = dirpath
		self.savingto = savingas
		gdir = os.path.join(dirpath, GRAPHSDIR)
		try:
			os.makedirs(gdir, exist_ok = True)
			if not savingas:	# graphs of trades imported (opswin), still temporary files, come in only now
				tmp = os.path.join(os.path.realpath(tempfile.gettempdir()), "")
				for t in self.trades:
					if t.graf and any(os.path.realpath(g).startswith(tmp) for g in t.graf):
						for e in self.storegraphs(t):
							print(e)
			self.saveaccount()
			for tbl in TABLES:
				self.savetable(tbl, filtered=filtered)
			if not savingas:
				self.marksaved()
			elif self.account and self.account.copygraphs:
				self.savegraphs(filtered=filtered)
		finally:
			self.dir = saved
			self.savingto = False

	@staticmethod
	def isRoadBook(path: str) ->bool:
		try:
			p1 = os.path.join(path, TRADESFILE)
			p2 = os.path.join(path, ACCOUNTFILE)
			return os.path.exists(p1) and os.path.exists(p2)
		except (OSError, TypeError):
			return False

	def path(self, fname: str) -> str:
		return os.path.join(self.dir, fname)

	@staticmethod
	def mknew(file_path: str) -> None:
		gdir = os.path.join(file_path, GRAPHSDIR)
		os.makedirs(gdir, exist_ok = True)
		files = [(ACCOUNTFILE, NEWACCOUNT), (CURRENCIESFILE, NEWCURRENCIES),
			(INSTRUMENTSFILE, NEWINSTRUMENTS), (SETUPSFILE, NEWSETUPS),
			(FEATURESFILE, NEWFEATURES), (TRADESFILE, NEWTRADES)]
		for fname, data in files:
			with open(os.path.join(file_path, fname), "w") as f:
				f.write(data)

	def mkgraphpath(self, t, nb = 0) -> str:
		d = os.path.join(self.dir, GRAPHSDIR)
		if nb == 0:
			p = os.path.join(d, f"trade{t.trade}{t.instrument.lower()}.png")
		else:
			p = os.path.join(d, f"trade{t.trade}{t.instrument.lower()}.{nb}.png")
		return p

	def graphpaths(self, t) -> list[str]:
		if t.graf is not None and len(t.graf) > 0:
			return t.graf
		d = os.path.join(self.dir, GRAPHSDIR)
		p = os.path.join(d, f"trade{t.trade}{t.instrument.lower()}.png")
		return [p]

	def loadaccount(self) -> list[dict]:
		fname = self.path(ACCOUNTFILE)
		aa, errors = load_objects_from_csv(fname, Account)
		for e in errors:
			e["file"] = fname
		if len(aa) == 0:
			raise ValueError(f"no account in {fname}")
		self.account = aa[0]
		return errors

	def saveaccount(self) -> None:
		fname = self.path(ACCOUNTFILE)
		copyfile(fname, fname+BCK)
		write_objects_to_csv(fname, [self.account], Account)

	def loadtable(self, tbl: "Table") -> list[dict]:
		"""load one CSV file into its list attribute and return the errors"""
		fname = self.path(tbl.file)
		cls = tbl.cls
		oldtrades = tbl.attr == "trades" and self.account.version < VERSION
		if oldtrades:
			cls = Trade1
		objs, errors = load_objects_from_csv(fname, cls, tbl.renames)
		for e in errors:
			e["file"] = fname
		if tbl.attr == "trades" and self.account.version != VERSION:
			self.account.version = VERSION
			if oldtrades:
				objs = [Trade.old2new(t) for t in objs]
		if tbl.attr == "trades":
			for t in objs:
				if t.graf:
					t.graf = [showpath(absto(g, self.dir)) for g in t.graf]
		objs = sorted(self.named(tbl, objs), key=tbl.key)
		setattr(self, tbl.attr, objs)
		if tbl.attr == "instruments":
			self.defaultsforinstruments()
		elif tbl.attr == "features":
			self.defaultsforfeatures()
		elif tbl.attr == "trades":
			self.defaultsfortrades()
		return errors

	@staticmethod
	def named(tbl: "Table", objs: list) -> list:
		"""objs without the empty rows: the ones with no name (a row added
		to a table and left blank)"""
		if tbl.name is None:
			return objs
		return [o for o in objs if not blank(tbl.name(o))]

	def savetable(self, tbl: "Table", filtered=False) -> None:
		fname = self.path(tbl.file)
		copyfile(fname, fname+BCK)
		objs = self.named(tbl, getattr(self, tbl.attr))
		if tbl.attr == "trades":
			if filtered:	# none listed: none saved
				objs = self.listedtrades()
			self.findgraphs(objs)
			kept = [t.graf for t in objs]
			try:
				for t in objs:
					t.graf = [self.storedgraph(t, i, g) for i, g in enumerate(t.graf or [])]
				write_objects_to_csv(fname, objs, tbl.cls, tbl.renames)
			finally:
				for t, g in zip(objs, kept):
					t.graf = g
			return
		write_objects_to_csv(fname, objs, tbl.cls, tbl.renames)

	def storedgraph(self, t, i: int, g: str) -> str:
		"""graph g, the i-th of t, as written in the trades file: relative to
		the roadbook directory when it is in it (or will be copied to it, when
		saving as another roadbook that copies its graphs)"""
		if self.savingto and self.account and self.account.copygraphs and g and os.path.exists(g):
			g = self.mkgraphpath(t, i)
		return relto(g, self.dir)

	def storegraphs(self, t) -> list[str]:
		"""copy the graphs of t that are not yet in the roadbook graphs
		directory there, named after the trade, keeping their order.
		Graphs already in that directory are left as they are.
		Returns the error messages."""
		gdir = os.path.realpath(self.path(GRAPHSDIR))
		os.makedirs(gdir, exist_ok=True)
		taken = {os.path.realpath(g) for g in t.graf}
		errs = []
		graf = []
		for src in t.graf:
			if os.path.dirname(os.path.realpath(src)) == gdir:
				graf.append(src)
				continue
			nb = 0
			while True:
				dst = self.mkgraphpath(t, nb)
				if os.path.realpath(dst) not in taken and not os.path.exists(dst):
					break
				nb += 1
			try:
				shutil.copyfile(src, dst)
				syncfile(dst)
				taken.add(os.path.realpath(dst))
				graf.append(dst)
			except Exception as e:
				errs.append(f"failed to copy {src}: {e}")
				graf.append(src)
		t.graf = graf
		syncfile(gdir)
		return errs

	def findgraphs(self, trades) -> None:
		"""set graf for trades without one, using PNGs named after the trade"""
		for t in trades:
			if t.graf is None or len(t.graf) == 0:
				t.graf = []
				for nb in range(6):
					npath = self.mkgraphpath(t, nb)
					if os.path.exists(npath):
						t.graf.append(npath)


	def savegraphs(self, filtered=False) -> None:
		trades = self.trades
		if filtered:
			trades = self.listedtrades()
		for t in trades:
			if t.graf is None or len(t.graf) == 0:
				continue
			for i,g in enumerate(t.graf):
				if not os.path.exists(g):
					continue
				npath = self.mkgraphpath(t, i)
				try:
					if os.path.samefile(g, npath):
						continue
				except OSError:	# not there yet
					pass
				try:
					shutil.copyfile(g, npath)
				except Exception as e:
					print(f"failed to copy graphic {e}", file=sys.stderr)
