#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_djcaptures.py
# RoadBook reads DayJournal's own chart images (Francisco, Dec 29): the
# trade one says it shows, kept in the PNG (its facts), and, from what
# the OCR read in DayJournal's charts (tests/data/djcaptures, written by
# DayJournal's tests/test_owncaptures.py -w), the instrument and the day.
#
import json
import os
import sys
import tempfile
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

def check(cond, what):
	if not cond:
		raise AssertionError(what)
	print("ok", what)

from PySide6.QtGui import QColor, QGuiApplication, QImage
app = QGuiApplication([])
import graphocr

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "djcaptures")
out = tempfile.mkdtemp()

# ---- DayJournal's facts in the PNG: the trade exact, no OCR ----
def utc(h, m):
	return int(datetime(2026, 12, 14, h, m, tzinfo=timezone.utc).timestamp())
facts = {"symbol": "MNQ", "kind": "d", "day": "2026-12-14", "tf": 1, "version": 1, "marks": [],
	"trades": [{"long": True, "entry": [utc(15, 5), 25010.0], "stop": [utc(15, 30), 24998.0],
		"target": [utc(15, 30), 25040.0], "exit": [utc(15, 25), 25040.0], "label": "Long #7"}]}
img = QImage(400, 300, QImage.Format.Format_RGB32)
img.fill(QColor("white"))
img.setText(graphocr.FACTSKEY, json.dumps(facts))
path = os.path.join(out, "day261214.png")
check(img.save(path, "PNG"), "a DayJournal image, with its facts")
check(graphocr.djfacts(path)["symbol"] == "MNQ", "its facts read back")
got = graphocr.TradeOCR.OCR(path, results=[])
check(got is not None and got.instr == "NASDAQ" and got.long is True, f"the trade: NASDAQ, long: {got}")
check(got.ptstp == 30 and got.ptsstop == 12 and got.success is True, "its target and stop points, won")
check(got.at == datetime.fromtimestamp(utc(15, 5)) and got.tin == got.at.time()
	and got.tout == datetime.fromtimestamp(utc(15, 25)).time(), "its times, local")
plain = os.path.join(out, "plain.png")
img.setText(graphocr.FACTSKEY, "")
QImage(400, 300, QImage.Format.Format_RGB32).save(plain, "PNG")
check(graphocr.djfacts(plain) is None, "a plain image has none")

# ---- what the OCR read in DayJournal's charts ----
for name in sorted(os.listdir(FIXTURES)):
	with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
		kept = json.load(f)
	results = [(b, t, c) for (t, c), b in zip(kept["raw"], kept["boxes"])]
	shot = os.path.join(out, name.replace(".json", ".png"))
	blank = QImage(kept["w"], kept["h"], QImage.Format.Format_RGB32)
	blank.fill(QColor("white"))
	blank.save(shot, "PNG")
	got = graphocr.TradeOCR.OCR(shot, results=results)
	check(got is not None and got.instr == "NASDAQ", f"{name}: the instrument, {got and got.instr}")
	check(got.at.date() == date(2026, 12, 14), f"{name}: the day in its title, not the file's: {got.at}")
print("ALL OK")
