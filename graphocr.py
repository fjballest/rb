import re
import os
import sys
import datetime
import time
import difflib
from dataclasses import dataclass

import functools
print = functools.partial(print, flush=True)

debug=os.getenv("DEBUG") == 'y'

def dprint(*args, **xargs):
	"""Print errors."""
	if not debug:
		return
	sys.stdout.flush()
	print(*args, file=sys.stderr, **xargs)

def readchart(path):
	"""the text in the chart at path, as [(box, text, confidence)...], read
	here (the window has it read in a process of its own, util/ocrworker.py)"""
	from util import ocr
	return ocr.readboxes(path)

def imread(path):
	import cv2
	return cv2.imread(path)

def s2i(s):
	try:
		s = s.replace(',','.').replace('..','.').replace('_','-')
		return round(float(s))
	except (TypeError, ValueError):
		return 0

def s2f(s):
	try:
		s = s.replace(',','.').replace('..','.').replace('_','-')
		return float(s)
	except (TypeError, ValueError):
		return 0

def s2t(s):
	try:
		s = re.sub(r"[,.*;'´`]", ":", s.strip())
		if re.fullmatch(r"\d{4}", s):	# the separator was lost
			s = s[:2] + ":" + s[2:]
		return datetime.datetime.strptime(s, "%H:%M").time()
	except (AttributeError, ValueError):
		return None

def defaultinstrs():
	"""(name, regex) for the instruments of DEFAULTAKA, for an OCR
	without a roadbook to tell them"""
	from data import DEFAULTAKA, RoadBook
	return [(n, re.compile("|".join(RoadBook.akapattern(x) for x in [n] + a), re.I))
		for n, a in DEFAULTAKA.items()]

def instrumentin(text, instrs=None):
	"""the instrument named in a text of the chart, or None. instrs is a
	list of (name, regex), the roadbook's instruments and their aka
	expressions; when two match, the longest match wins (NASDAX is the
	Nasdaq, not the DAX)"""
	if instrs is None:
		instrs = defaultinstrs()
	best, blen = None, 0
	for name, rx in instrs:
		for m in rx.finditer(text):
			if len(m.group(0)) > blen:
				best, blen = name, len(m.group(0))
	return best

def chartzone(texts, instr):
	"""the time zone the chart times are in: the UTC offset it shows
	(TradingView: 04:31:42 UTC-5), or New York for the Nasdaq, or None
	when they are already local"""
	for t in texts:
		m = re.search(r"UTC\s*([+-−]\s*\d{1,2})(?:[:.]?(\d\d))?", t)
		if m:
			h = int(m.group(1).replace("−", "-").replace(" ", ""))
			mins = int(m.group(2) or 0)
			return datetime.timezone(datetime.timedelta(hours=h, minutes=mins if h >= 0 else -mins))
	if instr == "NASDAQ":
		try:
			from zoneinfo import ZoneInfo
			return ZoneInfo("America/New_York")
		except Exception:
			return None
	return None

def tolocal(dt, tz):
	"""dt, a chart time in zone tz, as local time (naive)"""
	if tz is None:
		return dt
	return dt.replace(tzinfo=tz).astimezone().replace(tzinfo=None)

def labelcolor(img, box):
	""""green", "red", "blue" or None: the color of the label under a text
	box (TradingView marks the entry time in green and the exit in red,
	and the one of a drawing selected in blue)"""
	try:
		x0, y0, x1, y1 = box
		h, w = img.shape[:2]
		x0, x1 = max(0, int(x0)), min(w, int(x1))
		y0, y1 = max(0, int(y0)), min(h, int(y1))
		if x1 <= x0 or y1 <= y0:
			return None
		px = img[y0:y1, x0:x1].reshape(-1, 3)	# BGR
		import numpy
		b, g, r = (numpy.median(px[:, i]) for i in range(3))
	except Exception:
		return None
	if g > r + 50 and g > b + 20:
		return "green"
	if r > g + 70 and r > b + 50:
		return "red"
	if b > r + 70 and b > g + 50:
		return "blue"
	return None

DATERX = re.compile(r"(\d\d)-(\d\d)-(\d\d)")
TIMERX = re.compile(r"(?<!\d)(\d\d?[*.,:;'´`]\d\d|\d{4})(?!\d)")

FACTSKEY = "DayJournal"	# the PNG text where DayJournal keeps what its chart shows (its capture.withfacts)
HEADER = 0.08	# the title of a chart is above this share of its height

def djfacts(path):
	"""what a DayJournal image at path says its chart shows (symbol, day,
	time frame, trades, time marks), as a dict, or None: not one of its
	own, or not readable"""
	import json
	from PySide6.QtGui import QImageReader
	text = QImageReader(path).text(FACTSKEY)
	if not text:
		return None
	try:
		facts = json.loads(text)
	except ValueError:
		return None
	return facts if isinstance(facts, dict) else None

def titledate(img, results):
	"""the date (yy-mm-dd) in the title of a chart, as DayJournal's
	(MNQ · Mon 26-12-14), or None"""
	if img is None:
		return None
	h = img.shape[0]
	for bb, t, _ in results:
		_, y0, _, y1 = boxof(bb)
		m = DATERX.search(t)
		if m and (y0 + y1) / 2 <= HEADER * h:
			try:
				return datetime.date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
			except ValueError:
				continue
	return None

def boxof(bbox):
	"""(x0, y0, x1, y1) of a box given so, or as its corners"""
	if len(bbox) == 4 and all(isinstance(v, (int, float)) for v in bbox):
		return tuple(float(v) for v in bbox)
	xs = [p[0] for p in bbox]
	ys = [p[1] for p in bbox]
	return float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))

def timelabels(img, results):
	"""the date and time labels of the time axis, as [(datetime, color)]:
	"lun 26-11-09 02:59" (yy-mm-dd), read as one text or as the date and a
	time just right of it"""
	boxes = [(boxof(bb), t) for bb, t, _ in results]
	labels = []
	for (x0, y0, x1, y1), t in boxes:
		m = DATERX.search(t)
		if not m:
			continue
		try:
			d = datetime.date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
		except ValueError:
			continue
		box = [x0, y0, x1, y1]
		tm = None
		rest = TIMERX.search(t[m.end():])
		if rest:
			tm = s2t(rest.group(1))
		if tm is None:	# the time read apart, right after the date
			hh = y1 - y0
			near = [(bx0, b, tt) for b, tt in boxes for bx0 in [b[0]]
				if 0 <= b[0] - x1 <= 2 * hh and abs((b[1] + b[3]) / 2 - (y0 + y1) / 2) < hh / 2]
			for bx0, b, tt in sorted(near, key=lambda n: n[0]):
				r = TIMERX.search(tt)
				if r and s2t(r.group(1)) is not None:
					tm = s2t(r.group(1))
					box[2] = b[2]
					break
		if tm is None:
			continue
		labels.append((datetime.datetime.combine(d, tm), labelcolor(img, box)))
	return labels

POSRX = re.compile(r"\b(Stop|Objetivo|Target|Cerrado|Abierto|Closed|Open)\b")	# the labels of a position
# how far the entry and exit marks of the time axis may be from the
# middle of the labels of the position, in widths of them
MARKSLEFT = 3
MARKSRIGHT = 2

def union(boxes):
	"""the box (x0, y0, x1, y1) around boxes"""
	return (min(b[0] for b in boxes), min(b[1] for b in boxes),
		max(b[2] for b in boxes), max(b[3] for b in boxes))

def tradearea(img, results):
	"""where the trade is in the chart img, read as results ([(box, text,
	confidence)...]), as (x0, y0, x1, y1): the green and red labels of its
	position (target, stop, result: TradingView's) down to the time axis
	under them, from the entry to the exit marked there in color. None
	when there are no such labels"""
	boxes = [(boxof(bb), t) for bb, t, _ in results]
	pos = [b for b, t in boxes if POSRX.search(t) and labelcolor(img, b) in ("green", "red")]
	if not pos:
		return None
	area = union(pos)
	w = area[2] - area[0]
	mid = (area[0] + area[2]) / 2
	marks = [b for b, t in boxes if DATERX.search(t) and b[1] > area[3]
		and mid - MARKSLEFT * w <= (b[0] + b[2]) / 2 <= mid + MARKSRIGHT * w
		and labelcolor(img, b) is not None]
	if marks:	# those of the axis right under the trade (the pane's)
		top = min(b[1] for b in marks)
		axis = [b for b in marks if b[1] - top < b[3] - b[1]]
		area = union([area] + axis)
	return area

# the words in a chart that tell the trade's type: letter -> words. A
# word read counts when it is as close as TYPECLOSE to one of them (OCR
# misreads letters: BACKTES7), and spaces and dashes are ignored
TYPEWORDS = {"B": ("backtest",)}
TYPECLOSE = 0.8

def typein(texts):
	"""the letter of the trade type that a word of texts names, or None"""
	for t in texts:
		s = re.sub(r"[\s_-]+", "", t.lower())	# Back-test, BACK TEST
		for letter, words in TYPEWORDS.items():
			for w in words:
				if w in s:
					return letter
				for x in re.findall(r"\w+", t.lower()):
					if difflib.SequenceMatcher(None, x, w).ratio() >= TYPECLOSE:
						return letter
	return None

def findsetup(s, ss):
	"""the setup named in s: the longest name found, so ICTIFVG is not
	taken for IFVG. Blank names are skipped: "" is in any text, and a
	roadbook with an unnamed setup read every capture as that one."""
	s = s.lower()
	found = [x for x in ss if x and x.strip() and x.lower() in s]
	return max(found, key=len) if found else None

@dataclass
class TradeOCR:
	setup: str = None
	instr: str = None
	ptstp: int = None
	ptsstop: int = None
	success: bool = None
	long: bool = None
	at: datetime.datetime = None
	size: float = None
	tin: time = None
	tout: time = None
	texts: list = None	# all the text read, to suggest tags
	type: str = None	# the trade type named in it (B for BACKTEST), see typein
	area: tuple = None	# where the trade is in the chart, see tradearea

	def OCR(path, setups=None, instrs=None, results=None):
		"""the trade data in the chart at path; instrs: (name, regex) to tell
		the instrument, see instrumentin; results, the text read in it
		([(box, text, confidence)...]), else it is read now"""
		try:
			if setups is None:
				setups = []
			if instrs is None:
				instrs = defaultinstrs()
			facts = djfacts(path)
			if facts and facts.get("trades"):	# DayJournal's own: it says it, no need to guess
				return TradeOCR.fromfacts(facts, instrs)
			if results is None:
				results = readchart(path)
			return TradeOCR._OCR(path, [ x for x in setups ], instrs, results)
		except Exception as e:
			print("OCR:", e, file=sys.stderr)
			return None

	def fromfacts(facts, instrs):
		"""the trade a DayJournal image says it shows (see djfacts): its
		first one; times local, points rounded"""
		t = facts["trades"][0]
		e, s, g, x = t["entry"], t["stop"], t["target"], t.get("exit")
		sym = str(facts.get("symbol") or "")
		instr = instrumentin(sym, instrs) or sym or None
		d = 1 if t.get("long") else -1
		tin = datetime.datetime.fromtimestamp(e[0])
		tout = datetime.datetime.fromtimestamp(x[0]) if x else tin
		success = (x[1] - e[1]) * d > 0 if x else None
		return TradeOCR(None, instr, round(abs(g[1] - e[1])), round(abs(e[1] - s[1])), success, bool(t.get("long")),
			tin, None, tin.time(), tout.time(), [t["label"]] if t.get("label") else [])

	def _times(img, results, instr):
		"""when the trade went in and out, as local datetimes: the labels
		of the time axis, the green one for the entry and the red one for
		the exit (the latest of each: charts of longer bars round them
		down), converted from the chart's time zone. Without colors, the
		first two times found."""
		labels = timelabels(img, results)
		dprint("labels:", labels)
		tz = chartzone([t for _, t, _ in results], instr)
		ins = [dt for dt, c in labels if c == "green"]
		outs = [dt for dt, c in labels if c == "red"]
		tin = max(ins) if ins else None
		tout = max([o for o in outs if tin is None or o >= tin] or outs) if outs else None
		if tin is None and tout is None and labels:
			dts = [dt for dt, _ in labels]
			tin, tout = dts[0], dts[1] if len(dts) > 1 else dts[0]
		if tin is None and tout is None:
			tin, tout = TradeOCR._dates(results)
			return tin, tout, None
		tin = tolocal(tin or tout, tz)
		tout = tolocal(tout or tin, tz)
		return tin.time(), tout.time(), tin

	def _side(ys):
		"""long or short from where the labels of the position are: the
		stop under the target or the entry is a long"""
		s = ys.get("stop")
		other = ys.get("target", ys.get("entry"))
		if s is not None and other is not None and s != other:
			return bool(s > other)
		t, e = ys.get("target"), ys.get("entry")
		if t is not None and e is not None and t != e:
			return bool(t < e)
		return None

	# heuristics to get dates in vertical marks
	def _dates(results):
		tin=None
		tout=None
		saved=None
		for (bbox, text, confidence) in results:
			dprint('--r-->', text)
			match1 = re.search(r'(\d\d-\d\d-\d\d)', text)
			match = re.search(r'(\d\d-\d\d-\d\d)\s+(\d\d[*.,:]\d\d)', text)
			if match1 and not match:
				saved = text
				continue
			if saved is not None:
				match = re.search(r'(\d\d-\d\d-\d\d)\s+(\d\d[*.,:]\d\d)', text+' '+saved)
			saved=None
			if match:
				x = match.group(2)
				dprint('==r=> ', x)
				if tin is None:
					tin=s2t(x)
				else:
					tout=s2t(x)
				if tout is not None:
					break
		if tout is None:
			tout = tin
		if tin is None:
			tin = tout
		return tin, tout

	# heuristics for PRT/TradingView scans according to experience
	def _OCR(path, setups, instrs, results):
		first=True
		instr=None
		votes = {}	# instrument -> how many texts name it
		ys = {}		# "stop", "target", "entry" -> the middle of their labels
		sizenext = False
		ptstp=None
		ptsstop=None
		success=None
		long=None
		at=None
		setup = None
		size=None
		tin=None
		tout=None
		ltext=''
		try:
			mt = os.path.getmtime(path)
			at = datetime.datetime.fromtimestamp(mt)
		except OSError as e:
			print(f"OCR: {path}: {e}", file=sys.stderr)
		img = imread(path)	# for the colors of the labels

		dprint(f"setups: {setups}")
		for (bbox, text, confidence) in results:
			_, y0, _, y1 = boxof(bbox)
			ymid = (y0 + y1) / 2
			# the instrument named most; else the first name, usually
			named = instrumentin(text, instrs)
			if named:
				votes[named] = votes.get(named, 0) + 1
			if first:
				first = False
				if text.isupper():
					instr=text
			if re.search(r'\b(Cerrado|Abierto|Closed|Open)\b.*(PyG|P&L)', text):
				ys.setdefault("entry", ymid)
			if sizenext:	# "Cantidad:" ended the text before; the number came apart
				sizenext = False
				m = re.fullmatch(r'\s*(\d+([,.]\d+)?)\s*', text)
				if m and size is None:
					size = s2f(m.group(1))
					continue
			if re.search(r'Cantidad:\s*$', text):
				sizenext = True
			# combine separate strings if they seem to be split
			# PRT
			if 'nancia' in text or 'rdida' in text:
				if not 'pts' in text and 'pts' in ltext:
					text = ltext + text
				if not 'pips' in text and 'pips' in ltext:
					text = ltext + text
			dprint("-> ",text)
			if setup is None and len(setups) > 0:
				setup = findsetup(text.lower(), setups)

			# TradingView
			match = re.search(r'Stop:\s*([+-]?\d+([,.]+\d+)?)', text)
			if match:
				ys.setdefault("stop", ymid)
				x = match.group(1)
				ptsstop = s2i(x)
				ptsstop=abs(ptsstop)
				ltext = ''
				if long is None:
					long = False
				continue
			match = re.search(r'(?:Objetivo|Target):\s*([+-]?\d+([,.]+\d+)?)', text)
			if match:
				ys.setdefault("target", ymid)
				x = match.group(1)
				ptstp = s2i(x)
				ltext = ''
				if long is None:
					long = True
				ptstp=abs(ptstp)
				continue
			match = re.search(r'PyG:\s*([+-]?\d+([,.]+\d+)?)', text)
			if match:
				x = match.group(1)
				v = s2i(x)
				success = v > 0
				continue
			match = re.search(r'Cantidad:\s*([+-]?\d+([,.]+\d+)?)', text)
			if match:
				x = match.group(1)
				size = s2f(x)
				continue

			# PRT
			match = re.search(r'([+-]?\d+([,.]+\d+)?)\s*(pips|pts).*nancia', text)
			# sometimes the dot is missed, see if that's the case
			dotmatch = re.search(r'([+-]?\d+([,.]+\d+))\s*(pips|pts).*nancia', text)
			if match:
				dprint(f"MATCH: {text}, Confidence: {confidence:.2f}")
				x = match.group(1)
				ptstp = s2i(x)
				if not dotmatch:
					ptstp /= 100
				ltext = ''
				ptstp=abs(ptstp)
				continue
			match = re.search(r'([+-]?\d+([,.]+\d+)?)\s*(pips|pts).*rdida', text)
			dotmatch = re.search(r'([+-]?\d+([,.]+\d+))\s*(pips|pts).*rdida', text)
			if match:
				dprint(f"MATCH: {text}, Confidence: {confidence:.2f}")
				x = match.group(1)
				ptsstop = s2i(x)
				ptsstop=abs(ptsstop)
				if not dotmatch:
					ptsstop /= 100
				ltext = ''
				continue
			match = re.search(r'[PL](.*)(.*)nancia', text)
			if match:
				dprint("MATCH ", text)
				success = not 'cia:-' in text and not 'cia:_' in text
			ltext = text

		if votes:
			instr = max(votes, key=votes.get)
		# the stop below the entry (or the target) is a long, above it a short
		side = TradeOCR._side(ys)
		if side is not None:
			long = side
		tin, tout, when = TradeOCR._times(img, results, instr)
		if when is not None:
			at = when
		else:	# the day in the title, as DayJournal's charts have it, not the file's
			d = titledate(img, results)
			if d is not None:
				at = datetime.datetime.combine(d, at.time() if at else datetime.time())

		texts = [t for _, t, _ in results]
		to = TradeOCR(setup, instr, ptstp, ptsstop, success, long, at, size, tin, tout,
			texts, typein(texts), tradearea(img, results))
		dprint(to)
		return to

#
#	python3 graphocr.py chart.png...	the trade data read in each chart
#	python3 graphocr.py -a chart.png...	and all the text read
#
if __name__ == "__main__":
	args = sys.argv[1:]
	every = args[:1] == ["-a"]
	for a in args[1:] if every else args:
		print(a)
		results = readchart(a)
		if every:
			for _, text, conf in results:
				print(f"{conf:.2f} {text}")
		print(TradeOCR.OCR(a, results=results))
