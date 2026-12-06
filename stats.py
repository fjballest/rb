
from enum import IntEnum, IntFlag, auto
from dataclasses import dataclass, field
from datetime import date
from typing import Set
from data import Dir, Result, Trade, WDay
from query import Query

class StatKind(IntFlag):
	Tot = auto()
	Avg = auto()
	Cnt = auto()

class StatUnit(IntFlag):
	Euros = auto()
	Pts = auto()
	PtsNorm = auto()
	StopPts = auto()
	Success = auto()
	Failure = auto()

class StatPlot(IntEnum):
	Plot = auto()
	PerResult = auto()
	DayResult = auto()
	WeekResult = auto()
	MonthResult = auto()
	WeekPlot = auto()
	MonthPlot = auto()
	PerDay = auto()
	PerWeek = auto()
	PerMonth = auto()
	PerSetup = auto()
	PerInstrument = auto()
	PerWeekDay = auto()
	PerHour = auto()


# the filter language is in query.py; TextFilter is its old name
TextFilter = Query

@dataclass
class Filter:
	# features
	musthave: Set[str] = field(default_factory= set)
	canthave: Set[str] = field(default_factory= set)
	# if these are empty, then anyone is ok
	# for negative filters, caller would just build the resulting
	# set of matching entries
	instruments: Set[str] = field(default_factory= set)
	setups: Set[str] = field(default_factory= set)
	dirs: Set[Dir] = field(default_factory= set)
	results: Set[Result] = field(default_factory= set)
	hours: Set[int] = field(default_factory= set)
	wdays: Set[WDay] = field(default_factory= set)

	# if since >= until, no filter by date
	since: date = None
	until: date = None

	# words in the notes or features, see TextFilter; empty means any
	text: str = ""

	def apply(self, trades: list[Trade]) -> list[Trade]:
		if self.text and self.text.strip():
			trades = TextFilter(self.text).apply(trades)
		for mh in self.musthave:
			trades = [t for t in trades if t.hasfeature(mh)]
		for mh in self.canthave:
			trades = [t for t in trades if not t.hasfeature(mh)]
		if len(self.setups) > 0:
			trades = [t for t in trades if t.setup in self.setups]
		if len(self.instruments) > 0:
			trades = [t for t in trades if t.instrument in self.instruments]
		if len(self.dirs) > 0:
			trades = [t for t in trades if t.dir in self.dirs]
		if len(self.results) > 0:
			trades = [t for t in trades if t.result() in self.results]
		if len(self.hours) > 0:
			trades = [t for t in trades if t.hour() in self.hours]
		if len(self.wdays) > 0:
			trades = [t for t in trades if t.dayofweek() in self.wdays]
		if self.since is not None and self.until is not None and self.since < self.until:
			trades = [t for t in trades if self.since <= t.datein <= self.until]
		return trades

	@staticmethod
	def thisday(trades: list[Trade]) -> list[Trade]:
		if len(trades) == 0:
			return trades
		d = trades[-1].datein
		return [t for t in trades if t.datein == d]

	@staticmethod
	def thisweek(trades: list[Trade]) -> list[Trade]:
		if len(trades) == 0:
			return trades
		y = trades[-1].year()
		w = trades[-1].week()
		return [t for t in trades if t.year() == y and t.week() == w]

	@staticmethod
	def thismonth(trades: list[Trade]) -> list[Trade]:
		if len(trades) == 0:
			return trades
		y = trades[-1].year()
		m = trades[-1].month()
		return [t for t in trades if t.year() == y and t.month() == m]

def tradevalue(t: Trade, u: StatUnit, tots=False) -> float:
	if t is None:
		return 0.0
	match u:
		case StatUnit.Euros:
			return t.ptseuros()
		case StatUnit.Pts:
			return t.points()
		case StatUnit.PtsNorm:
			return t.ptsnorm()
		case StatUnit.Success:
			if t.isOK():
				return 1
			if tots and t.isKO():
				return -1
			return 0
		case StatUnit.Failure:
			if t.isKO():
				return 1
			if tots and t.isOK():
				return -1
			return 0
		case StatUnit.StopPts:
			return t.stoppoints()
		case _:
			return t.ptseuros()

def drawdowns(ts: list[Trade], u: StatUnit) -> list[float]:
	"""after each trade, how far the running total is below its highest
	value so far (0 or less): the underwater curve"""
	tot = peak = 0.0
	dd = []
	for t in ts:
		tot += tradevalue(t, u, tots=True)
		peak = max(peak, tot)
		dd.append(tot - peak)
	return dd

def maxdrawdown(ts: list[Trade], u: StatUnit) -> tuple[float, int, int]:
	"""the largest fall of the running total from a high, as (amount, a
	positive number, index of the trade of the high, index of the trade
	of the low); (0, -1, -1) when it never falls"""
	tot = peak = 0.0
	ipeak = -1
	best = (0.0, -1, -1)
	for i, t in enumerate(ts):
		tot += tradevalue(t, u, tots=True)
		if tot > peak:
			peak, ipeak = tot, i
		if peak - tot > best[0]:
			best = (peak - tot, ipeak, i)
	return best

def streaks(ts: list[Trade]) -> tuple[int, int]:
	"""the longest runs of OK and of KO trades in a row (neutral ones
	don't break a run)"""
	ok = ko = bestok = bestko = 0
	for t in ts:
		if t.isOK():
			ok, ko = ok + 1, 0
		elif t.isKO():
			ok, ko = 0, ko + 1
		bestok, bestko = max(bestok, ok), max(bestko, ko)
	return bestok, bestko

class StatTotals:
	"""the totals of trades in unit u. Besides counts, totals and averages
	of all, OK, KO and neutral trades: profitfactor (won / lost),
	payoff (average OK / average KO), best and worst trade, maxdd (the
	largest drawdown) and maxddpcent (of the account, for euros), and the
	longest runs of OK and KO trades"""
	def __init__(self, acc, trades, u = StatUnit.Euros):
		self.account = acc.account if acc else 0
		self.ntrades = 0
		self.total = 0.0
		self.average = 0.0
		self.nok = 0
		self.nko = 0
		self.nneutral = 0
		self.averageok = 0.0
		self.averageko = 0.0
		self.averageneutral = 0.0
		self.totalok = 0.0
		self.totalko = 0.0
		self.totalneutral = 0.0
		self.pcent = 0.0
		self.okpcent = 0.0
		self.kopcent = 0.0
		self.neutralpcent = 0.0
		for t in trades:
			v = tradevalue(t, u)
			self.total += v
			self.ntrades += 1
			if t.isOK():
				self.nok += 1
				self.totalok += v
			elif t.isKO():
				self.nko += 1
				self.totalko += v
			else:
				self.nneutral += 1
				self.totalneutral += v
		self.average = self.total / self.ntrades if self.ntrades>0 else 0
		self.averageok = self.totalok / self.nok if self.nok >0 else 0
		self.averageko = self.totalko / self.nko if self.nko>0 else 0
		self.averageneutral = self.totalneutral / self.nneutral if self.nneutral>0 else 0
		self.okpcent = 100 * self.nok / self.ntrades if self.ntrades > 0 else 0
		self.kopcent = 100 * self.nko / self.ntrades if self.ntrades > 0 else 0
		self.neutralpcent = 100 * self.nneutral / self.ntrades if self.ntrades > 0 else 0
		if acc and acc.account > 0:
			self.pcent = self.total / acc.account * 100
		vals = [tradevalue(t, u) for t in trades]
		won = sum(v for v in vals if v > 0)
		lost = -sum(v for v in vals if v < 0)
		self.profitfactor = won / lost if lost > 0 else (float("inf") if won > 0 else 0.0)
		self.payoff = abs(self.averageok / self.averageko) if self.averageko else 0.0
		self.best = max(vals) if vals else 0.0
		self.worst = min(vals) if vals else 0.0
		self.maxdd, ipeak, ilow = maxdrawdown(trades, u)
		self.maxddpeak = trades[ipeak] if ipeak >= 0 else None
		self.maxddlow = trades[ilow] if ilow >= 0 else None
		self.maxddpcent = 0.0
		if acc and acc.account > 0 and u == StatUnit.Euros and ipeak >= 0:
			high = acc.account + sum(vals[:ipeak + 1])
			self.maxddpcent = 100 * self.maxdd / high if high > 0 else 0.0
		self.okrun, self.korun = streaks(trades)

def tradevaluetots(ts: list[Trade], u: StatUnit, initial=0) -> list[float]:
	tots = []
	for t in ts:
		initial += tradevalue(t, u, tots=True)
		tots.append(initial)
	return tots

def forkind(iset, vdict, vcnt, k):
	iset = [str(i) for i in iset]
	if k == StatKind.Cnt:
		return iset, [vcnt[i] for i in iset]

	vals = [vdict[i] for i in iset]
	if k == StatKind.Avg:
		for i, v in enumerate(vals):
			n = vcnt[iset[i]]
			if n != 0:
				vals[i] = v / n
	return iset, vals

def perfunc(ts: list[Trade],
		u: StatUnit, k: StatKind, fn, nb=None) -> tuple[list[str],list[float]]:
	vals = []
	labels = []
	cnts = []
	val = 0
	cnt = 0
	lastlabel = None
	for t in ts:
		label = fn(t)
		if lastlabel != label:
			if lastlabel:
				vals.append(val)
				labels.append(lastlabel)
				cnts.append(cnt)
			val = 0
			cnt = 0
		val = val + tradevalue(t, u)
		cnt = cnt + 1
		lastlabel = label
	if lastlabel:
		vals.append(val)
		labels.append(lastlabel)
		cnts.append(cnt)
	if k == StatKind.Cnt:
		if nb and len(cnts) > nb:
			labels = labels[-nb:]
			cnts = cnts[-nb:]
		return labels, cnts
	if k == StatKind.Avg:
		for i, v in enumerate(vals):
			if cnts[i] != 0:
				vals[i] = vals[i] / cnts[i]
	if nb and len(vals) > nb:
		labels = labels[-nb:]
		vals = vals[-nb:]
	return labels, vals

def perday(ts: list[Trade], u: StatUnit, k: StatKind, nb=None) -> tuple[list[str],list[float]]:
	fn = lambda t: t.datein.isoformat() if t.datein else "none"
	return perfunc(ts, u, k, fn, nb)

def perweek(ts: list[Trade], u: StatUnit, k: StatKind, nb=None) -> tuple[list[str],list[float]]:
	fn = lambda t: f"{t.year()}-{t.week()}" if t.datein else "none"
	return perfunc(ts, u, k, fn, nb)

def permonth(ts: list[Trade], u: StatUnit, k: StatKind, nb=None) -> tuple[list[str],list[float]]:
	fn = lambda t: f"{t.year()}-{t.month()}" if t.datein else "none"
	return perfunc(ts, u, k, fn, nb)



def perfield(ts: list[Trade], u: StatUnit, k: StatKind, fn) -> tuple[list[str],list[float]]:
	iset = sorted(set([fn(t) or "none" for t in ts]))
	vdict = {i:0 for i in iset}
	vcnt = {i:0 for i in iset}
	for t in ts:
		nm = fn(t) or "none"
		v = tradevalue(t, u)
		vdict[nm] += v
		vcnt[nm] += 1
	return forkind(iset, vdict, vcnt, k)

def perresult(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.result().name)

def perhour(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: f"{t.hour():02d}")


def perdayofweek(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.dayofweek().name)


def persetup(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.setup)

def perinstrument(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.instrument)


def perdirection(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.dir.name if t.dir else "none")

def pertype(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	return perfield(ts, u, k, lambda t: t.type)

def perfeature(ts: list[Trade], u: StatUnit, k: StatKind, nb = 0) -> tuple[list[str],list[float]]:
	"""like perfield, but a trade counts for each of its features"""
	vdict, vcnt = {}, {}
	for t in ts:
		v = tradevalue(t, u)
		for f in (t.has or ()) or ("none",):
			vdict[f] = vdict.get(f, 0) + v
			vcnt[f] = vcnt.get(f, 0) + 1
	return forkind(sorted(vdict, key=str.casefold), vdict, vcnt, k)
