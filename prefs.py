#
# RoadBook's small preference files: plain text in ~/lib/roadbook, one
# "name = value" line each, easy to read and edit by hand. Lines starting
# with # and blank lines are ignored; the first = splits the name from
# the value, and spaces around both are dropped.
#
#	~/lib/roadbook/filters	the filters saved with a name (name = expression)
#	~/lib/roadbook/columns	the columns of each table (table = order, -hidden)
#	~/lib/roadbook/stats	the order and expansion of the statistics
#	~/lib/roadbook/typetoggles	the trade types hidden (hidden = B R)
#
import os
import sys

from util import appconf

def path(name):
	"""the path of the preference file name"""
	return appconf.libpath("roadbook", name)

def load(name) -> dict:
	"""the name = value lines of the file name, in order; {} if missing"""
	d = {}
	try:
		with open(path(name), encoding="utf-8") as f:
			for ln in f:
				ln = ln.strip()
				if not ln or ln.startswith("#") or "=" not in ln:
					continue
				k, v = ln.split("=", 1)
				if k.strip():
					d[k.strip()] = v.strip()
	except FileNotFoundError:
		pass
	except OSError as e:
		print(f"rb: {path(name)}: {e}", file=sys.stderr)
	return d

def save(name, d: dict, header=None):
	"""write d as the file name, a name = value line per entry"""
	p = path(name)
	try:
		os.makedirs(os.path.dirname(p), exist_ok=True)
		tmp = p + ".new"
		with open(tmp, "w", encoding="utf-8") as f:
			if header:
				for ln in header.splitlines():
					f.write(f"# {ln}\n")
			for k, v in d.items():
				k = " ".join(str(k).replace("=", " ").split())
				v = " ".join(str(v).split())	# one line
				f.write(f"{k} = {v}\n")
		os.replace(tmp, p)
	except OSError as e:
		print(f"rb: {p}: {e}", file=sys.stderr)

def get(name, key, default=None):
	return load(name).get(key, default)

def put(name, key, value, header=None):
	"""set one entry of the file name, keeping the others"""
	d = load(name)
	if value is None:
		d.pop(key, None)
	else:
		d[key] = value
	save(name, d, header)
