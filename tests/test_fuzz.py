#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_fuzz.py [seed [steps]]
# Random operations on the trades, as a user does them: add (with or
# without a capture dropped), edit (form, cell, Replace All), delete, the
# B/D/R toggles, filters (text box and window), groups, save, save as,
# reload, a trade imported, trades sent by DayJournal, a crash and a start
# again, Recompute Euros, the stats. After each one the roadbook must hold
# the trades a simple model says it holds, the table and the stats must
# list only trades of the roadbook, saved means on disk, and
# changed means dirty. With no seed, a few seeds are run, briefly.
#
import os
import random
import re
import shutil
import sys
from datetime import date, datetime, time, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakeuser
from fakeuser import app
import addedtrades
import datawin
from util import tvops
import opswin
import tradeform
from data import Dir, RoadBook, Trade

TYPES = "BDR"
FILTERS = ["", "setup:ICT", "setup:Rebote", "instrument:DAX", "result:OK", "#fomo", "dir:long",
	"since:261110", "!type:[B]", "bad:((", "@nosuchfilter"]
SEEDS = 6
STEPS = 60

ok = True
def check(c, what):
	global ok
	if not c:
		print("FAIL " + what, flush=True)
	ok = ok and c
	return c

class Fuzz:
	"""a window on the fake roadbook and what it should hold"""
	def __init__(self, seed):
		self.r = random.Random(seed)
		self.seed = seed
		self.log = []
		shutil.rmtree(fakeuser.R)	# a new roadbook for each seed
		RoadBook.mknew(fakeuser.R)
		self.w = fakeuser.opened()
		self.want = {t.trade: t.type or "D" for t in self.w.rb.trades}	# number: type
		self.ondisk = dict(self.want)
		self.form = {}	# what the next form gets
		tradeform.TradeEdit.exec = lambda form: self.fill(form)
		datawin.QMessageBox.information = staticmethod(lambda *_: None)
		datawin.DataWindow.askuser = lambda *_: True
		opswin.djlink.capture = lambda *_, **__: None	# no DayJournal here

	def fill(self, form):
		f = self.form
		if f.get("capture"):
			form.adddropped([fakeuser.capture(f"shot{self.r.randrange(10**6)}.png")])
		form.typebox.setCurrentIndex(form.typebox.findData(f["type"]))
		form.instrbox.setCurrentText(f["instr"])
		form.setupbox.setCurrentText(f["setup"])
		form.datebox.setDate(f["date"])
		form.timeinbox.setTime(time(9, 0))
		form.timeoutbox.setTime(time(9, 30))
		form.dirbox.setCurrentText(f["dir"])
		for box, v in ((form.tpbox, "40"), (form.stopbox, "20"), (form.outbox, f["out"]), (form.sizebox, "1")):
			box.setText(v)
		form.notesbox.setPlainText(f["notes"])
		if f.get("cancel"):
			form.reject()
			return form.result()
		form.accept()
		return form.result()

	def newform(self):
		r = self.r
		self.form = {"type": r.choice(TYPES), "instr": r.choice(["NASDAQ", "DAX"]),
			"setup": r.choice(["ICT", "Rebote"]), "date": date(2026, 11, r.randint(1, 30)),
			"dir": r.choice(["Long", "Short"]), "out": r.choice(["40", "-20", "0"]),
			"notes": r.choice(["", "#fomo late", "took the low"]),
			"capture": r.random() < 0.3, "cancel": r.random() < 0.1}

	def listed(self):
		return self.w.tradestbl.model.objects

	def pick(self):
		ts = self.listed()
		return self.r.choice(ts) if ts else None

	# ------------------------------------------------------------ the operations

	def add(self):
		self.newform()
		before = self.w.rb.nextId()
		self.w.tradestbl.add_row()
		if not self.form["cancel"]:
			self.want[before] = self.form["type"]
		return f"add {before} {self.form}"

	def edit(self):
		t = self.pick()
		if t is None:
			return "edit none"
		self.newform()
		self.form["capture"] = False
		self.w.tradestbl.selectobj(t)
		self.w.tradestbl.edit_row()
		if not self.form["cancel"]:
			self.want[t.trade] = self.form["type"]
		return f"edit {t.trade} {self.form}"

	def cell(self):
		"""a type typed in its cell of the table"""
		t = self.pick()
		if t is None:
			return "cell none"
		M = self.w.tradestbl.model
		ty = self.r.choice(TYPES)
		M.setData(M.index(M.reveal(t), M.field_pos["type"]), ty)
		self.want[t.trade] = ty
		return f"cell {t.trade} type {ty}"

	def replace(self):
		"""Replace All in the notes of the trades listed"""
		a, b = self.r.sample(["low", "high", "fomo"], 2)
		self.w.tradestbl.model.replaceall(re.compile(a), b)
		return f"replace {a} {b}"

	def delete(self):
		t = self.pick()
		if t is None:
			return "delete none"
		self.w.tradestbl.selectobj(t)
		self.w.tradestbl.delete_row()
		del self.want[t.trade]
		return f"delete {t.trade}"

	def toggles(self):
		hidden = {x for x in TYPES if self.r.random() < 0.4}
		self.w.showtypes(hidden)
		return f"hide {sorted(hidden)}"

	def text(self):
		f = self.r.choice(FILTERS)
		self.w.quicktext.settext(f)
		self.w.setquickfilter(f)	# without waiting for its timer
		return f"filter {f!r}"

	def groups(self):
		self.w.tradestbl.model.toggleall()
		return "toggle groups"

	def save(self):
		self.w.saveroadbook()
		self.ondisk = dict(self.want)
		return "save"

	def saveas(self):
		"""Save (Filtered) Roadbook As: the trades listed into another
		folder; into its own it is a plain save (it lost the rest, 4.3.1)"""
		rb = self.w.rb
		listed = sorted(t.trade for t in rb.listedtrades())
		own = self.r.random() < 0.3
		d = rb.dir + "/" if own else os.path.join(fakeuser.D, f"as{self.r.randrange(10**6)}")
		datawin.QFileDialog.getSaveFileName = staticmethod(lambda *_: (d, ""))
		self.w.saveroadbookas()
		if own:
			self.ondisk = dict(self.want)
		else:
			other = RoadBook()
			other.load(d)
			check(sorted(t.trade for t in other.trades) == listed,
				f"seed {self.seed}: saved as {[t.trade for t in other.trades]}, not those listed {listed}")
		return f"save as {'its own folder' if own else 'another'}, {listed} listed"

	def reload(self):
		# the trades added and not saved are put back (the user is asked)
		added = {a.trade: a.type or "D" for a in addedtrades.pending(self.w.rb)}
		self.w.reload()
		for _ in range(2):
			app.processEvents()
		self.want = self.ondisk | {n: t for n, t in added.items() if n in self.want and n not in self.ondisk}
		return f"reload, {sorted(added)} added"

	def imported(self):
		n = self.w.rb.nextId()
		t = Trade(n, "NASDAQ", "ICT", date(2026, 11, 20), Dir.Long, 1, time(10, 0), time(10, 30), 40, 20, 40, 80, [], "", set())
		t.type = self.r.choice(TYPES)
		opswin.add(self.w, t)
		self.want[t.trade] = t.type
		return f"import {n} {t.type}"

	def winfilter(self):
		"""the filter window's filter, with the text box's"""
		f = self.r.choice(FILTERS[:-2])
		try:
			q = self.w.mkquery(f) if f else None
		except ValueError as e:	# the window says so, and filters nothing new
			return f"window filter {f!r}: {e}"
		self.w.setfilter(q)
		return f"window filter {f!r}"

	def djimport(self):
		"""trades sent by DayJournal (opswin.importops): new ones added,
		known ones not; saved at once when nothing else was unsaved"""
		at = datetime(2026, 11, self.r.randint(1, 30), self.r.randint(9, 15), self.r.choice([0, 30]))
		d = tvops.todict(tvops.Op(self.r.randrange(1, 10**6), "CME_MINI:MNQZ2026", self.r.choice([1, -1]), at,
			20000, 1, at + timedelta(minutes=5), 20010, 20, type=self.r.choice(TYPES)))
		got = opswin.importops(self.w, [d])
		for _, n in got.get("added", []):
			t = addedtrades.find(self.w.rb.trades, n)
			self.want[n] = t.type if t is not None else "lost"
		if got.get("saved"):
			self.ondisk = dict(self.want)
		return f"from DayJournal {d['at']}: {got}"

	def crash(self):
		"""RoadBook killed and started again: what was not saved is gone,
		but the trades added are put back (the user is asked)"""
		added = {a.trade: a.type or "D" for a in addedtrades.pending(self.w.rb)}
		self.w.hide()
		self.w.rb.marksaved()	# so it never asks to save
		self.w = fakeuser.opened()
		self.want = self.ondisk | {n: t for n, t in added.items() if n in self.want and n not in self.ondisk}
		return f"crash, {sorted(added)} added"

	def recompute(self):
		self.w.recomputelisted()
		return "recompute euros listed"

	def stats(self):
		self.w.stats()
		return "stats"

	OPS = [(add, 6), (edit, 3), (cell, 2), (replace, 1), (delete, 3), (toggles, 3), (text, 3), (groups, 1), (save, 2), (saveas, 1), (reload, 1), (imported, 1),
		(winfilter, 2), (djimport, 2), (crash, 1), (recompute, 1), (stats, 1)]

	def step(self):
		fns, weights = zip(*self.OPS)
		fn = self.r.choices(fns, weights)[0]
		self.log.append(fn(self))
		for _ in range(2):
			app.processEvents()
		return self.invariants()

	# ------------------------------------------------------------ what must hold

	def invariants(self):
		rb = self.w.rb
		where = f"seed {self.seed} after {self.log[-1]}"
		has = {t.trade: t.type or "D" for t in rb.trades}
		good = check(len(has) == len(rb.trades), f"{where}: trade numbers repeat: {[t.trade for t in rb.trades]}")
		good &= check(has == self.want, f"{where}: the roadbook has {has}, not {self.want}")
		ids = {id(t) for t in rb.trades}
		good &= check(all(id(t) in ids for t in self.listed()), f"{where}: the table lists trades not in the roadbook")
		good &= check(all(id(t) in ids for t in rb.listedtrades()), f"{where}: listedtrades has trades not in the roadbook")
		M = self.w.tradestbl.model
		good &= check([id(t) for t in M.objects] == [id(t) for t in rb.listedtrades()], f"{where}: the table does not show listedtrades")
		good &= check(M.source is rb.trades, f"{where}: the table's source is not the roadbook's trades")
		sw = self.w.statswindow
		if sw is not None:
			good &= check([id(t) for t in sw.trades()] == [id(t) for t in rb.listedtrades()],
				f"{where}: the stats count other trades than those listed")
		disk = {t.trade: t.type or "D" for t in self.diskrb().trades}
		good &= check(disk == self.ondisk, f"{where}: on disk {disk}, not {self.ondisk}")
		good &= check(has == disk or rb.dirty, f"{where}: not dirty with {has} in memory and {disk} on disk")
		return good

	def diskrb(self):
		rb = RoadBook()
		rb.load(fakeuser.R)
		return rb

def run(seed, steps):
	f = Fuzz(seed)
	for _ in range(steps):
		if not f.step():
			print("steps:\n\t" + "\n\t".join(f.log), flush=True)
			break
	f.w.rb.marksaved()
	f.w.close()

args = [int(a) for a in sys.argv[1:]]
if args:
	run(args[0], args[1] if len(args) > 1 else STEPS)
else:
	for s in range(SEEDS):
		run(s, STEPS)
print("ALL OK" if ok else "FAILED", flush=True)
os._exit(0 if ok else 1)	# as the app ends: PySide's clean up at exit can hang
