#
# The filter language of RoadBook: the text boxes of the trades tab and
# of the filter window, and the filters saved with a name.
#
#	words		in the notes or the features (as AutoFeatures finds them)
#	key:value	the trade's key is value
#	key:[a, b, c]	the trade's key is one of a, b, c
#	!x		not x
#	x y		x and y
#	x | y		x or y
#	( )		grouping
#	@name		the filter saved as name
#	#word		the same as tag:word
#
# Keys (and their short names): instrument (instr, i), setup (s),
# feature (feat, has, f), tag (t: a tag of the trade's tags column, a #tag
# in its notes, one of its features, or the name of its type), type (the trade's type: D, demo...), dir (direction:
# Long, Short), result (res: OK, KO, Neutral), day (wday: Mon...Fri),
# hour (h: 9 or 9-11), since and until (a date: yymmdd, yyyymmdd or
# yyyy-mm-dd). Names ignore case and * matches any letters in them.
# GRAMMAR below is its grammar.
#
import fnmatch
import re
from datetime import date

from data import Dir, Result, RoadBook, Trade, WDay

# the grammar of the language, in the notation of all the grammars: 'x'
# is the text x, [a] is a or nothing, a* none or more of a, a+ one or
# more, a | b either, ( ) group and # starts a comment. Case is ignored.
# The manual and doc/DESIGN.md show it as it is here (tests/test_grammars.py).
GRAMMAR = """
filter := [or]
or     := and ('|' and)*
and    := not+                # terms one after another: all of them
not    := '!' not | '(' or ')' | term
term   := '@' name            # the filter saved as name
        | '#' word            # short for tag:word
        | key ':' values
        | word                # a whole word of the notes, features, tags
values := '[' value (',' value)* ']' | '"' text '"' | value
key    := 'instrument' | 'instr' | 'i' | 'setup' | 's'
        | 'feature' | 'feat' | 'has' | 'f' | 'tag' | 't' | 'type'
        | 'dir' | 'direction' | 'result' | 'res' | 'day' | 'wday'
        | 'hour' | 'h' | 'since' | 'until' | 'filter'
value  := name                # of instrument, setup, feature, tag, type, filter
        | dir | result | wday | hours | date
dir    := 'long' | 'l' | 'buy' | 'short' | 'sh' | 'sell'
result := 'ok' | 'win' | 'ko' | 'loss' | 'neutral' | 'neut' | 'be'
wday   := 'mon' | 'monday' | 'tue' | 'tuesday' | 'wed' | 'wednesday'
        | 'thu' | 'thursday' | 'fri' | 'fry' | 'friday'
        | 'sat' | 'saturday' | 'sun' | 'sunday'
hours  := hour ['-' hour]     # hour 0 to 23
date   := yymmdd | yyyymmdd | yyyy '-' mm '-' dd
word   := char+               # char: any but blanks and ! | ( ); * any letters
name   := word
text   := any characters but "
"""

KEYS = {
	"instrument": "instrument", "instr": "instrument", "i": "instrument",
	"setup": "setup", "s": "setup",
	"feature": "feature", "feat": "feature", "has": "feature", "f": "feature",
	"tag": "tag", "t": "tag",
	"type": "type",
	"dir": "dir", "direction": "dir",
	"result": "result", "res": "result",
	"day": "day", "wday": "day",
	"hour": "hour", "h": "hour",
	"since": "since", "until": "until",
	"filter": "filter",
}
# the keys a trade has one value of, and those it may have many of
SINGLE = ("instrument", "setup", "type", "dir", "result", "day", "hour")
MULTI = ("feature", "tag")

DIRS = {"long": Dir.Long, "l": Dir.Long, "buy": Dir.Long,
	"short": Dir.Short, "sh": Dir.Short, "sell": Dir.Short}
RESULTS = {"ok": Result.OK, "win": Result.OK, "ko": Result.KO, "loss": Result.KO,
	"neutral": Result.Neutral, "neut": Result.Neutral, "be": Result.Neutral}
DAYS = {"mon": WDay.Mon, "monday": WDay.Mon, "tue": WDay.Tue, "tuesday": WDay.Tue,
	"wed": WDay.Wed, "wednesday": WDay.Wed, "thu": WDay.Thu, "thursday": WDay.Thu,
	"fri": WDay.Fry, "fry": WDay.Fry, "friday": WDay.Fry,
	"sat": WDay.Sat, "saturday": WDay.Sat, "sun": WDay.Sun, "sunday": WDay.Sun}

TOKRE = re.compile(r'[!|()]|@[\w.-]+|[A-Za-z]\w*:\[[^\]]*\]?|[A-Za-z]\w*:"[^"]*"|[^\s!|()]+')
KEYRE = re.compile(r"([A-Za-z]\w*):(.*)$", re.S)

def parsedate(s) -> date:
	"""a date written yymmdd, yyyymmdd or yyyy-mm-dd"""
	t = s.replace("-", "").replace("/", "")
	try:
		if len(t) == 6 and t.isdigit():
			return date(2000 + int(t[:2]), int(t[2:4]), int(t[4:]))
		if len(t) == 8 and t.isdigit():
			return date(int(t[:4]), int(t[4:6]), int(t[6:]))
	except ValueError:
		pass
	raise ValueError(f"bad date {s!r} (yymmdd or yyyy-mm-dd)")

def parsehours(s) -> range:
	m = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", s.strip())
	if not m:
		raise ValueError(f"bad hour {s!r} (9 or 9-11)")
	a = int(m.group(1))
	b = int(m.group(2)) if m.group(2) else a
	if a > 23 or b > 23 or b < a:
		raise ValueError(f"bad hour {s!r}")
	return range(a, b + 1)

def splitvalues(s) -> list[str]:
	"""the values of key:[a, b, c], key:"a b" or key:a"""
	if s.startswith("["):
		if not s.endswith("]"):
			raise ValueError("missing ]")
		vals = [v.strip().strip('"').strip() for v in s[1:-1].split(",")]
	else:
		vals = [s.strip('"').strip()]
	vals = [v for v in vals if v]
	if not vals:
		raise ValueError("no values")
	return vals

def namematcher(v):
	"""a function telling if a name is v, ignoring case, * matching any letters"""
	if "*" in v or "?" in v:
		pat = re.compile(fnmatch.translate(v.casefold()))
		return lambda x: x is not None and pat.match(str(x).casefold()) is not None
	cv = v.casefold()
	return lambda x: x is not None and str(x).casefold() == cv

class Query:
	"""trades matching a filter expression (see the top of the file).
	known maps instrument, setup, feature, tag and type to the names the
	roadbook has: a name not among them is an error (wildcards aside).
	types maps a trade type's letter to its name (see tradetypes).
	saved maps names to the expressions of the filters saved, for @name.
	A bad expression raises ValueError when the query is made. An empty
	one matches every trade."""
	def __init__(self, text: str, known=None, saved=None, types=None, _inside=()):
		self.text = text or ""
		self.known = known
		self.saved = saved or {}
		self.types = types or {}
		self.inside = _inside
		self.toks = TOKRE.findall(self.text)
		self.pos = 0
		self.expr = None
		if self.toks:
			self.expr = self.parseor()
			if self.pos < len(self.toks):
				raise ValueError(f"unexpected {self.toks[self.pos]!r}")

	@classmethod
	def tokens(cls, text):
		return TOKRE.findall(text)

	def peek(self):
		return self.toks[self.pos] if self.pos < len(self.toks) else None

	def parseor(self):
		terms = [self.parseand()]
		while self.peek() == "|":
			self.pos += 1
			terms.append(self.parseand())
		return terms[0] if len(terms) == 1 else ("or", terms)

	def parseand(self):
		terms = []
		while self.peek() not in (None, "|", ")"):
			terms.append(self.parsenot())
		if not terms:
			tok = self.peek()
			raise ValueError("expression missing " + (f"before {tok!r}" if tok else "at the end"))
		return terms[0] if len(terms) == 1 else ("and", terms)

	def parsenot(self):
		tok = self.peek()
		if tok == "!":
			self.pos += 1
			if self.peek() in (None, "|", ")"):
				raise ValueError("! needs something after it")
			return ("not", self.parsenot())
		if tok == "(":
			self.pos += 1
			e = self.parseor()
			if self.peek() != ")":
				raise ValueError("missing )")
			self.pos += 1
			return e
		self.pos += 1
		if tok.startswith("@"):
			return self.ref(tok[1:])
		if tok.startswith("#") and len(tok) > 1:
			return self.field("tag", [tok[1:]])
		m = KEYRE.match(tok)
		if m and not m.group(1).isdigit():
			key = KEYS.get(m.group(1).lower())
			if key is None:
				raise ValueError(f"unknown key {m.group(1)!r}: " + ", ".join(sorted(set(KEYS.values()))))
			return self.field(key, splitvalues(m.group(2)))
		pat = RoadBook.namepattern(tok, wild="*" in tok)
		return ("word", tok, re.compile(rf"(?<!\w)(?:{pat})(?!\w)", re.IGNORECASE))

	def ref(self, name):
		if name in self.inside:
			raise ValueError(f"filter @{name} uses itself")
		if name not in self.saved:
			raise ValueError(f"no saved filter @{name}")
		sub = Query(self.saved[name], self.known, self.saved, self.types, self.inside + (name,))
		return ("ref", name, sub.expr)

	def checkknown(self, key, vals):
		names = (self.known or {}).get(key)
		if names is None:
			return vals
		byfold = {n.casefold(): n for n in names}
		out = []
		for v in vals:
			if "*" in v or "?" in v:
				out.append(v)
			elif v.casefold() in byfold:
				out.append(byfold[v.casefold()])
			else:
				raise ValueError(f"no {key} named {v!r}")
		return out

	def field(self, key, vals):
		"""("field", key, values shown, a test of a trade)"""
		if key == "filter":
			if len(vals) == 1:
				return self.ref(vals[0])
			return ("or", [self.ref(v) for v in vals])
		if key in ("since", "until"):
			if len(vals) != 1:
				raise ValueError(f"{key} takes one date")
			d = parsedate(vals[0])
			if key == "since":
				return ("field", key, vals, lambda t: t.datein is not None and t.datein >= d)
			return ("field", key, vals, lambda t: t.datein is not None and t.datein <= d)
		if key == "dir":
			ds = {self.lookup(DIRS, v, "direction") for v in vals}
			return ("field", key, [d.name for d in ds] if len(ds) == len(vals) else vals,
				lambda t: t.dir in ds)
		if key == "result":
			rs = {self.lookup(RESULTS, v, "result") for v in vals}
			return ("field", key, vals, lambda t: t.result() in rs)
		if key == "day":
			ws = {self.lookup(DAYS, v, "day") for v in vals}
			return ("field", key, vals, lambda t: t.datein is not None and t.dayofweek() in ws)
		if key == "hour":
			hs = set()
			for v in vals:
				hs.update(parsehours(v))
			return ("field", key, vals, lambda t: t.timein is not None and t.hour() in hs)
		if key == "type":
			vals = self.checktypes(vals)
			ms = [namematcher(v) for v in vals]
			return ("field", key, vals, lambda t: any(m(self.typeof(t, True)) or m(self.typeof(t)) for m in ms))
		vals = self.checkknown(key, vals)
		ms = [namematcher(v) for v in vals]
		if key == "instrument":
			return ("field", key, vals, lambda t: any(m(t.instrument) for m in ms))
		if key == "setup":
			return ("field", key, vals, lambda t: any(m(t.setup) for m in ms))
		if key == "feature":
			return ("field", key, vals, lambda t: any(m(f) for m in ms for f in (t.has or ())))
		# tag: a #tag of the notes or the name of its type
		return ("field", key, vals, lambda t: any(m(x) for m in ms for x in self.tagsof(t)))

	def checktypes(self, vals):
		if not self.types:
			return vals
		names = {**{k.casefold(): k for k in self.types}, **{v.casefold(): v for v in self.types.values()}}
		out = []
		for v in vals:
			if "*" in v or "?" in v:
				out.append(v)
			elif v.casefold() in names:
				out.append(names[v.casefold()])
			else:
				raise ValueError(f"no trade type {v!r}: " + ", ".join(f"{k} {n}" for k, n in self.types.items()))
		return out

	def typeof(self, t, letter=False):
		k = getattr(t, "type", None) or ""
		return k if letter else self.types.get(k, "")

	def tagsof(self, t):
		"""its tags, #tags in its notes, features and the name of its type:
		features and tags are all tags when searching"""
		tags = t.alltags() + sorted(t.has or ())
		n = self.typeof(t)
		return tags + [n] if n else tags

	@staticmethod
	def lookup(table, v, what):
		x = table.get(v.casefold())
		if x is None:
			raise ValueError(f"bad {what} {v!r}")
		return x

	@staticmethod
	def eval(e, t, texts):
		op = e[0]
		if op == "word":
			if texts[0] is None:
				texts[0] = [t.notes or ""] + sorted(t.has or ()) + sorted(t.tags or ())
			return any(e[2].search(x) for x in texts[0])
		if op == "field":
			return e[3](t)
		if op == "ref":
			return e[2] is None or Query.eval(e[2], t, texts)
		if op == "not":
			return not Query.eval(e[1], t, texts)
		if op == "and":
			return all(Query.eval(x, t, texts) for x in e[1])
		return any(Query.eval(x, t, texts) for x in e[1])

	def match(self, t: Trade) -> bool:
		if self.expr is None:
			return True
		return self.eval(self.expr, t, [None])

	def apply(self, trades: list[Trade]) -> list[Trade]:
		if self.expr is None:
			return trades
		return [t for t in trades if self.match(t)]

	def __str__(self):
		return render(self.expr)

# ------------------------------------------------ the text of an expression

PREC = {"or": 0, "and": 1, "not": 2}

def fmtvalue(v):
	return f'"{v}"' if re.search(r"[\s,\[\]()|!]", v) else v

def render(e, outer=-1) -> str:
	"""the text of an expression"""
	if e is None:
		return ""
	op = e[0]
	if op == "word":
		return e[1]
	if op == "ref":
		return "@" + e[1]
	if op == "field":
		vals = e[2]
		if len(vals) == 1 and not re.search(r"[\s,\[\]]", vals[0]):
			return f"{e[1]}:{vals[0]}"
		return f"{e[1]}:[" + ", ".join(v.replace(",", "") for v in vals) + "]"
	if op == "not":
		s = "!" + render(e[1], PREC["not"])
	elif op == "and":
		s = " ".join(render(x, PREC["and"]) for x in e[1])
	else:
		s = " | ".join(render(x, PREC["or"]) for x in e[1])
	return f"({s})" if PREC[op] < outer or (op != "not" and PREC[op] == outer) else s

def conjuncts(e) -> list:
	"""the terms that must all hold"""
	if e is None:
		return []
	return list(e[1]) if e[0] == "and" else [e]

def join(terms):
	if not terms:
		return None
	return terms[0] if len(terms) == 1 else ("and", terms)

def ownterm(e, key):
	"""(negated, values) when e is a term the filter window's list for key
	shows: key:[...] or !key:[...] (for features and tags, a positive term
	with one value: each must be there); else None"""
	neg = False
	if e[0] == "not":
		neg, e = True, e[1]
	if e[0] != "field" or e[1] != key:
		return None
	if key in MULTI and not neg and len(e[2]) != 1:
		return None
	return neg, list(e[2])

def keystate(text, key) -> tuple[list[str], list[str]]:
	"""the values the trades must have (or be one of) and must not have for
	key, as the terms of text that all hold say; ValueError if bad"""
	q = Query(text)
	pos, neg = [], []
	for e in conjuncts(q.expr):
		o = ownterm(e, key)
		if o is None:
			continue
		(neg if o[0] else pos).extend(v for v in o[1] if v not in (neg if o[0] else pos))
	return pos, neg

def setkey(text, key, pos, neg) -> str:
	"""text with the terms of key the filter window shows replaced by those
	saying pos and neg: for features and tags each of pos must be there and
	none of neg; for the others the trade's must be one of pos and none of neg"""
	q = Query(text)
	terms = conjuncts(q.expr)
	at = None
	kept = []
	for e in terms:
		if ownterm(e, key) is not None:
			if at is None:
				at = len(kept)
			continue
		kept.append(e)
	new = []
	if pos:
		if key in MULTI:
			new += [("field", key, [v], None) for v in pos]
		else:
			new.append(("field", key, list(pos), None))
	if neg:
		new.append(("not", ("field", key, list(neg), None)))
	if at is None:
		at = len(kept)
	return render(join(kept[:at] + new + kept[at:]))

def setdate(text, key, d) -> str:
	"""text with its since: or until: term set to d (None to drop it)"""
	q = Query(text)
	kept = [e for e in conjuncts(q.expr) if not (e[0] == "field" and e[1] == key)]
	if d is not None:
		kept.append(("field", key, [d.strftime("%y%m%d")], None))
	return render(join(kept))

def datestate(text, key):
	"""the date of the since: or until: term of text, or None"""
	for e in conjuncts(Query(text).expr):
		if e[0] == "field" and e[1] == key:
			return parsedate(e[2][0])
	return None

def known(rb) -> dict:
	"""the names of a roadbook, for Query's known"""
	return {"instrument": rb.instrumentNames(), "setup": rb.setupNames(),
		"feature": rb.featureNames(),
		"tag": rb.tagNames() + rb.featureNames() + list(tradetypes().values())}

# ------------------------------------------------ trade types

DEFTYPES = {"D": "demo", "R": "real", "B": "backtest"}

def tradetypes() -> dict:
	"""letter -> name of the trade types, from ~/lib/roadbook"""
	import prefs
	d = prefs.load("tradetypes")
	return d or dict(DEFTYPES)

def savetradetypes(d):
	import prefs
	prefs.save("tradetypes", d)

def hiddentypes() -> set:
	"""the trade types (letters) the toolbar's toggles hide"""
	import prefs
	return set(prefs.get("settings", "hiddentypes", "").split())

def savehiddentypes(hidden):
	import prefs
	prefs.put("settings", "hiddentypes", " ".join(sorted(hidden)))

def savedfilters() -> dict:
	import prefs
	return prefs.load("filters")

def savefilters(d):
	import prefs
	prefs.save("filters", d)
