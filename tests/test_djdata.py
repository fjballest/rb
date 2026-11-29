import os, sys, shutil, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date, time, datetime
import djdata, data
from csv_mapper import load_objects_from_csv, write_objects_to_csv
ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what); ok = ok and c
src = "/mnt/user-data/uploads/pylg/example/trades.csv"
tbl = [t for t in data.TABLES if t.attr == "trades"][0] if hasattr(data, "TABLES") else None
ren = {"datein": "date", "has": "with"}
ts, errs = load_objects_from_csv(src, data.Trade, ren)
check(ts and not errs and ts[0].pricein is None, f"an old trades file loads, without prices ({len(ts)} trades)")
dj = os.environ.get("DJDIR", "/mnt/user-data/uploads/DayJournalNQ")
if not os.path.isdir(dj):
	print("no DayJournal data: skipped"); sys.exit(0)
check(djdata.symbolof(dj) == "MNQ", "the symbol of the DayJournal data")
os.environ["TZ"] = "Europe/Madrid"; time_ = __import__("time"); time_.tzset()
t = data.Trade(1, "NASDAQ", "x", date(2026, 11, 20), data.Dir.Long, 1, time(16, 0), time(16, 30), 40, 20, 40, 80)
r = djdata.request(t); c = djdata.candles(dj, r["at"] - 60, r["exitat"] + 60)
k = djdata.candleat(c, r["at"]); j = djdata.candleat(c, r["exitat"])
t.out = round(((c.h[j] + c.l[j]) - (c.h[k] + c.l[k])) / 2 / 0.25) * 0.25
t.tp = abs(t.out)
inst = data.Instrument("NASDAQ", ["MNQ*", "NQ*"])
n, bad = djdata.inferprices([t], lambda name: inst, dj)
check(n == 1 and not bad and t.pricein, f"inferred: {t.pricein} {t.pricestop} {t.pricetp} {t.priceout} {bad}")
check(abs(t.priceout - t.pricein - t.out) < 0.01 and abs(t.pricein - t.pricestop - 20) < 0.01 and abs(t.pricetp - t.pricein - t.tp) < .01,
	"the stop, target and exit at their points from the entry")
check(c.l[k] <= t.pricein <= c.h[k] and c.l[j] <= t.priceout <= c.h[j], "in the candles of the entry and the exit")
d2 = data.Trade(2, "DAX", "x", date(2026, 11, 20), data.Dir.Long, 1, time(16, 0), time(16, 30), 40, 20, 40, 80)
n, bad = djdata.inferprices([d2], lambda name: data.Instrument("DAX", ["*dax*"]), dj)
check(n == 0 and bad and "not MNQ" in bad[0][1], "not for another instrument: " + str(bad and bad[0][1]))
out = tempfile.mkdtemp()
p = os.path.join(out, "trades.csv")
write_objects_to_csv(p, ts + [t], data.Trade, ren)
head = open(p).readline().strip().split(";")
check(head[-4:] == ["PRICEIN", "PRICESTOP", "PRICETP", "PRICEOUT"] or [h.strip('"').lower() for h in head[-4:]] == ["pricein", "pricestop", "pricetp", "priceout"],
	"the prices are written after the other columns: " + str(head[-5:]))
ts2, errs = load_objects_from_csv(p, data.Trade, ren)
check(not errs and ts2[-1].pricein == t.pricein and ts2[0].pricein is None, "and load back")
import json, djlink
q = json.loads(djlink.request(t))
check(q["price"] == t.pricein and q["tpprice"] == t.pricetp and q["sl"] == t.pricestop, "sent to DayJournal with the trade")
shutil.rmtree(out)
print("ALL OK" if ok else "FAILED")
