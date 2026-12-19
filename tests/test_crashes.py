#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_crashes.py
# RoadBook killed at each file operation it makes while a trade is added
# and saved, and while one left by a crash is put back; with and without
# filters, and with a roadbook that loses the trades added (the bug of
# v4.2). After each crash RoadBook is started again and must end with the
# trade saved once, its capture in the roadbook, and the old trades still
# there. Before the form is accepted in full, only the capture must be left.
#
# Each run is a process of its own (RUN), so a crash is a real one.
#
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CRASHED = 9	# the exit status of a run killed
SHOT = "shot.png"
NEWNAME = "trade3nasdaq.png"	# what it is called once its trade is added

# ---------------------------------------------------------------- a run: RUN what filter bug crashat

def crashes(at):
	"""exit, as killed, at the at-th file operation from now (0: never):
	odd ones before it is made, even ones after it; a copy or a file
	written is left half done"""
	import addedtrades
	import data
	count = 0
	def step():
		nonlocal count
		count += 1
		if count == at:
			os._exit(CRASHED)
	def halfcopy(src, dst):
		with open(src, "rb") as f, open(dst, "wb") as g:
			b = f.read()
			g.write(b[:len(b) // 2])
	def wrap(mod, name, half=None):
		fn = getattr(mod, name)
		def wrapped(*args, **kw):
			nonlocal count
			step()
			if half is not None and count + 1 == at:
				half(*args)
				os._exit(CRASHED)
			r = fn(*args, **kw)
			step()
			return r
		setattr(mod, name, wrapped)
	for name in ("replace", "remove", "rename", "fsync"):
		wrap(os, name)
	wrap(shutil, "copyfile", halfcopy)
	wrap(addedtrades, "totrash")
	return lambda: count

def setfilter(w, name):
	if name == "types":
		w.showtypes({"B", "R"})
	elif name == "own type":	# the one of the trade added
		w.showtypes({"D"})
	elif name == "text":
		w.quicktext.settext("setup:ICT")
	elif name == "nothing":	# matches no trade
		w.quicktext.settext("instrument:DAX")

def run(what, flt, bug, at):
	sys.path.insert(0, HERE)
	import fakeuser
	import objtbl
	if bug == "bug":	# the roadbook loses the trades added, still listed (as in v4.2)
		import data
		lost = []
		def lose(self, t, addtrade=data.RoadBook.addtrade):
			addtrade(self, t)
			if not lost:	# the first only: put back, it stays
				lost.append(t)
				self.trades.remove(t)
		data.RoadBook.addtrade = lose
	w = None
	if what == "add":
		w = fakeuser.opened()
		setfilter(w, flt)
		shot = os.path.join(fakeuser.D, SHOT)
		made = crashes(at)
		w.tradestbl.add_row([shot])
	elif what == "start":
		made = crashes(at)
		w = fakeuser.opened()
	w.saveroadbook()
	if not w.mayleave("Quit"):
		print("could not quit")
		os._exit(1)
	print(made())
	sys.stdout.flush()
	os._exit(0)

# ---------------------------------------------------------------- the checks

def start(d, *args):
	env = dict(os.environ, FAKEUSERDIR=d, QT_QPA_PLATFORM="offscreen")
	return subprocess.run([sys.executable, os.path.abspath(__file__), "RUN", *map(str, args)], env=env,
		capture_output=True, text=True, timeout=120)

def prepare():
	"""a folder with a roadbook of the trades OLD, and a capture"""
	d = tempfile.mkdtemp()
	with open(os.path.join(d, SHOT), "wb") as f:
		f.write(b"the first capture")
	r = start(d, "add", "none", "ok", 0)
	assert r.returncode == 0, r.stderr
	for n in os.listdir(os.path.join(d, "trash")):	# the first trade's
		os.remove(os.path.join(d, "trash", n))
	with open(os.path.join(d, SHOT), "wb") as f:
		f.write(CAPTURE)
	return d
OLD = [1, 2]	# the example of a new roadbook, and the one prepare adds
ADDED = 3
CAPTURE = b"the capture dropped on the trade added"

def copyof(base):
	"""a copy of the folder base, the list of trades added naming the files in it"""
	d = tempfile.mkdtemp()
	shutil.copytree(base, d, dirs_exist_ok=True)
	p = os.path.join(d, "rb", "added.txt")
	if os.path.exists(p):
		with open(p, encoding="utf-8", newline="") as f:
			text = f.read()
		with open(p, "w", encoding="utf-8", newline="") as f:
			f.write(text.replace(base, d))
	return d

def same(path):
	with open(path, "rb") as f:
		return f.read() == CAPTURE

def wrong(d, mayneverbe):
	"""what is wrong in folder d once RoadBook started again and quit, or
	None. mayneverbe: the trade may not have been accepted before the crash"""
	sys.path.insert(0, os.path.join(HERE, ".."))
	from data import RoadBook
	rb = RoadBook()
	rb.load(os.path.join(d, "rb"))
	if os.path.exists(os.path.join(d, "rb", "added.txt")):
		return "the list is still there"
	numbers = [t.trade for t in rb.trades]
	shot = os.path.join(d, SHOT)
	infolder = [n for n in (SHOT, NEWNAME) if os.path.exists(os.path.join(d, n))]
	intrash = os.listdir(os.path.join(d, "trash"))
	if len(infolder) + len(intrash) != 1:
		return f"the capture is gone, or twice: {infolder} {intrash}"
	if numbers not in (OLD, OLD + [ADDED]):
		return f"trades {numbers}"
	if numbers == OLD:
		return None if mayneverbe and os.path.exists(shot) and same(shot) else "the trade was lost"
	if infolder:
		return f"the trade was saved and its capture left as {infolder}"
	t = rb.trades[-1]
	if not any(os.path.exists(g) and same(g) for g in t.graf):
		return f"no good copy of the capture: {t.graf}"
	return None

def crashrun(args):
	"""crash one run and start again; (args, whether it crashed, what is wrong)"""
	what, flt, bug, at, base = args
	d = copyof(base)
	r = start(d, what, flt, bug, at)
	listed = os.path.exists(os.path.join(d, "rb", "added.txt"))
	if r.returncode not in (0, CRASHED):
		bad = "failed: " + r.stderr[-400:]
	else:
		again = start(d, "start", "none", "ok", 0)
		bad = wrong(d, what == "add" and not listed) if again.returncode == 0 else "can't start again: " + again.stderr[-400:]
	shutil.rmtree(d, ignore_errors=True)
	return args, r.returncode == CRASHED, bad

def main():
	ok = True
	base = prepare()
	left = copyof(base)	# as a crash before saving leaves it
	n = 0
	while not os.path.exists(os.path.join(left, "rb", "added.txt")):
		n += 1
		start(left, "add", "none", "ok", n)
	cases = [("add", flt, bug, base) for bug in ("ok", "bug")
		for flt in ("none", "types", "own type", "text", "nothing")] + [("start", "none", "ok", left)]
	with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
		for what, flt, bug, b in cases:
			d = copyof(b)	# how many file operations it makes
			r = start(d, what, flt, bug, 0)
			steps = int(r.stdout.split()[-1]) if r.returncode == 0 else 0
			bad = wrong(d, False) if r.returncode == 0 else r.stderr[-400:]
			done = list(pool.map(crashrun, [(what, flt, bug, at, b) for at in range(1, steps + 1)]))
			bads = [f"crash {a[3]}: {why}" for a, _, why in done if why]
			if bad:
				bads.insert(0, f"no crash: {bad}")
			good = steps > 0 and not bads and all(c for _, c, _ in done)
			name = {"add": "a trade added and saved", "start": "a trade put back after a crash"}[what]
			print(("ok " if good else "FAIL ") + f"{name}, filter: {flt}"
				+ (", the roadbook losing it" if bug == "bug" else "") + f": {steps} crashes", *bads[:6], sep="\n\t" if bads else "")
			ok = ok and good
	print("ALL OK" if ok else "FAILED", flush=True)
	return 0 if ok else 1

if __name__ == "__main__":
	if sys.argv[1:2] == ["RUN"]:
		run(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
	else:
		sys.exit(main())
