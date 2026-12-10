#
# headless tests: QT_QPA_PLATFORM=offscreen python3 tests/test_ops.py
# File ▸ Import Operations: TradingView's lists of trades read (tvops.py),
# and the window that imports those checked, with captures that a fake
# DayJournal makes, as the real one does (see link.py and multitf.py there).
#
import faulthandler
faulthandler.dump_traceback_later(80, exit=True)
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["HOME"] = tempfile.mkdtemp()
os.environ["TZ"] = "Europe/Madrid"
time.tzset()
from datetime import date, datetime, time as tm

ok = True
def check(c, what):
	global ok
	print(("ok " if c else "FAIL ") + what)
	ok = ok and bool(c)

from util import tvops

D = tempfile.mkdtemp()
ES = os.path.join(D, "es.csv")
with open(ES, "w", encoding="utf-8") as f:
	f.write("﻿Símbolo,Número de operación,Tipo,Fecha y hora,Núm. de orden,Señal,Precio,Tamaño (cant.),"
		"Tamaño de la posición (valor),PyG netas EUR,Rentabilidad %,Comisión EUR,PyG acumuladas EUR,PyG acumuladas %\n"
		'CME_MINI:MNQZ2026,1,Salida en largo,"27 nov 2026, 16:37",1,1,26516.5,2,96906.66,12.45,0.01,4,12.45,0.12\n'
		'CME_MINI:MNQZ2026,1,Entrada en largo,"27 nov 2026, 16:36",2,2,26512,2,96906.66,12.45,0.01,4,12.45,0.12\n'
		'CME_MINI:MNQZ2026,2,Salida en corto,"30 nov 2026, 08:43",3,3,27090.5,2,97054.69,238.71,0.2,4,251.16,2.5\n'
		'CME_MINI:MNQZ2026,2,Entrada en corto,"30 nov 2026, 08:00",4,4,27156.75,2,97054.69,238.71,0.2,4,251.16,2.5\n'
		'CME_MINI:MNQZ2026,3,Salida en largo,"30 nov 2026, 09:20",5,5,27050,1,97054.69,-25.1,-0.03,2,226.06,2.2\n'
		'CME_MINI:MNQZ2026,3,Entrada en largo,"30 nov 2026, 09:17",6,6,27062.5,1,97054.69,-25.1,-0.03,2,226.06,2.2\n')
EN = os.path.join(D, "en.csv")
with open(EN, "w", encoding="utf-8") as f:
	f.write("Trade #,Type,Signal,Date/Time,Price USD,Contracts,Profit USD\n"
		"1,Exit short,x,2026-11-27 16:37,26500.25,1,10.5\n"
		"1,Entry short,x,2026-11-27 16:30,26505.5,1,10.5\n")

ops, bad = tvops.read(ES)
check(len(ops) == 3 and not bad, "the Spanish list read: a trade of each entry and exit")
o = ops[0]
check((o.number, o.dir, o.at, o.price, o.exitat, o.exitprice, o.size, o.pnl) ==
	(1, 1, datetime(2026, 11, 27, 16, 36), 26512.0, datetime(2026, 11, 27, 16, 37), 26516.5, 2, 12.45), "its entry and exit")
check(ops[1].dir == -1 and ops[1].points() == 66.25 and ops[2].points() == -12.5, "the points of shorts and losses")
en, bad = tvops.read(EN)
check(len(en) == 1 and en[0].dir == -1 and en[0].points() == 5.25 and en[0].pnl == 10.5, "and an English one")
check(tvops.root("CME_MINI:MNQZ2026") == "MNQ" and tvops.root("MNQ1!") == "MNQ" and tvops.root("FX:EURUSD") == "EURUSD",
	"the instrument of a symbol")
check(tvops.when("Nov 27, 2026, 4:37 PM") == datetime(2026, 11, 27, 16, 37) and tvops.when("27/11/2026 16:37") == datetime(2026, 11, 27, 16, 37),
	"other ways of writing times")
check(tvops.number("1.234,5") == 1234.5 and tvops.number("1,234.5") == 1234.5 and tvops.number("−3") == -3, "numbers")
try:
	bogus = os.path.join(D, "x.csv")
	open(bogus, "w").write("a,b\n1,2\n")
	tvops.read(bogus)
	check(False, "not a list of trades refused")
except ValueError:
	check(True, "not a list of trades refused")
check(tvops.tolocal(datetime(2026, 11, 27, 10, 36), "America/New_York") == datetime(2026, 11, 27, 16, 36),
	"times of another zone made local ones")

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
import data
from data import RoadBook
from util import appconf
appconf.LIBDIR = D	# settings of its own, not the user's ~/lib
R = os.path.join(D, "rb")
RoadBook.mknew(R)
rb = RoadBook()
rb.load(R)
check(rb.findInstrument("MNQZ2026") is not None, "the new roadbook knows the micro Nasdaq: " + str(rb.instrumentname("MNQZ2026")))
t = tvops.totrade(ops[1], rb, "ICT")
check((t.instrument, t.setup, t.datein, t.timein, t.timeout, t.dir, t.lots, t.out, t.tp, t.stop, t.euros) ==
	(rb.instrumentname("MNQ"), "ICT", date(2026, 11, 30), tm(8, 0), tm(8, 43), data.Dir.Short, 2, 66.25, 66.25, 20.0, 238.71),
	"a trade made of one: " + str(t))
check((t.pricein, t.priceout, t.pricetp, t.pricestop) == (27156.75, 27090.5, 27090.5, None), "with its prices")
t3 = tvops.totrade(ops[2], rb)
check(t3.tp == 0 and t3.stop == 12.5 and t3.euros == -25.1, "a loss stops out")
import dataclasses
o3 = ops[2]
lost = dataclasses.replace(o3, stop=o3.exitprice, target=o3.price + o3.dir * 25)
t4 = tvops.totrade(lost, rb)
check(t4.tp == 25 and t4.stop == 12.5 and t4.pricetp == lost.target and t4.pricestop == lost.stop,
	"a loss with its stop and target given keeps the target it missed: " + str((t4.tp, t4.stop, t4.pricetp)))

# a fake DayJournal: it answers a capture with a PNG at the path asked
fake = r'''
import json, sys
from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import QGuiApplication, QImage, QColor
from PySide6.QtNetwork import QLocalServer
app = QGuiApplication([])
name = sys.argv[2]
QLocalServer.removeServer(name)
srv = QLocalServer()
assert srv.listen(name)
log = open(sys.argv[1], "a")
def accept():
	while srv.hasPendingConnections():
		s = srv.nextPendingConnection()
		buf = bytearray()
		def read(s=s, buf=buf):
			buf.extend(bytes(s.readAll()))
			if b"\n" in buf:
				verb, _, rest = bytes(buf).split(b"\n")[0].decode().partition(" ")
				r = json.loads(rest) if rest.strip() else {}
				if verb == "goto":
					log.write(json.dumps(r) + "\n"); log.flush()
				if r.get("capture"):
					img = QImage(330, 115, QImage.Format.Format_RGB32); img.fill(QColor("white"))
					img.save(r["capture"])
				s.write(b"ok\n"); s.flush(); s.disconnectFromServer()
		s.readyRead.connect(read)
srv.newConnection.connect(accept)
QTimer.singleShot(60000, app.quit)
app.exec()
'''
LOG = os.path.join(D, "dj.log")
from util import applink
from util.upath import samepath
import djlink
djlink.SERVER = f"dayjournal3-test{os.getpid()}"	# not the DayJournal running here
djlink.command = lambda: None	# none started
dj = subprocess.Popen([sys.executable, "-c", fake, LOG, djlink.SERVER], env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
for _ in range(100):
	if applink.up(djlink.SERVER):
		break
	time.sleep(0.1)

from datawin import DataWindow
import opswin
w = DataWindow(app, [R])
w.changedata(rb)
w.show()
n0 = len(rb.trades)
win = opswin.openoperations(w, ES)
app.processEvents()
check(win is not None and win.table.rowCount() == 3, "the window lists them")
win.table.setCurrentCell(1, 1)
app.processEvents()
time.sleep(0.3)
reqs = [json.loads(l) for l in open(LOG)]
check(reqs and reqs[-1].get("edit") and reqs[-1].get("position") and not reqs[-1].get("multitf") and reqs[-1]["trade"] == 2 and reqs[-1]["price"] == 27156.75 and reqs[-1]["dir"] == -1,
	"going to one shows it in DayJournal, to edit it, with its prices")
win.togglecurrent()
win.table.setCurrentCell(2, 1)
win.togglecurrent()
check(win.checks() == [False, True, True], "Space checks them")
win.setupbox.setEditText("ICT")
win.importchecked()
app.processEvents()
new = rb.trades[n0:]
check(len(new) == 2 and [t.timein for t in new] == [tm(8, 0), tm(9, 17)], "the two checked imported")
gdir = os.path.join(R, data.GRAPHSDIR)
g0 = set(os.listdir(gdir)) if os.path.isdir(gdir) else set()
check(all(len(t.graf) == 1 and os.path.exists(t.graf[0]) and os.path.dirname(t.graf[0]) != gdir for t in new),
	"each with its capture, kept out of the roadbook until it is saved")
caps = [json.loads(l) for l in open(LOG) if '"capture"' in l]
check(len(caps) == 2 and all(c["multitf"] for c in caps) and caps[0]["trade"] == new[0].trade, "asked to DayJournal for each, by number")
check(rb.dirty and rb.findSetup("ICT") is not None and new[0].setup == "ICT", "with the setup given, added to the roadbook")
rb.save()
check(all(len(t.graf) == 1 and os.path.dirname(t.graf[0]) == gdir and os.path.exists(t.graf[0]) for t in new)
	and len(set(os.listdir(gdir)) - g0) == 2, "saved, in the roadbook's graphs: " + str([t.graf for t in new]))
check(win.table.item(1, opswin.RBCOL).text() == f"trade {new[0].trade}", "the window says the roadbook has them now")
win.checkall(True)
check(win.checks() == [True, False, False], "and Check All leaves them")
dj.kill()
dj.wait()
win.capbox.setChecked(True)
from PySide6.QtWidgets import QMessageBox
said = []
QMessageBox.warning = staticmethod(lambda *a, **k: said.append(a[2]))
win.importchecked()
check(len(rb.trades) == n0 + 2 and said and "not running" in said[0], "without DayJournal, nothing imported, and it says why")
win.capbox.setChecked(False)
win.importchecked()
check(len(rb.trades) == n0 + 3 and rb.trades[-1].graf == [], "or imported without captures")
check(tvops.ispositions(ES) and tvops.ispositions(EN) and not tvops.ispositions(bogus) and not tvops.ispositions(R),
	"a list of trades told by its header")
win.close()
rest = opswin.dropped(w, [EN, bogus])
check(rest == [bogus] and w.opswin is not None and w.opswin.path == EN and w.opswin.table.rowCount() == 1,
	"dropped on the window, a list of trades opens to import, the rest is left")
w.opswin.close()
check(win.typebox.currentData() == "D", "TradingView's trades are demo in the window")
opswin.SERVER = f"rb3-test{os.getpid()}"	# not the RoadBook running here
srv = opswin.serve(w)
check(srv is not None and opswin.serve(w) is None, "RoadBook listens for DayJournal, once")
from PySide6.QtNetwork import QLocalSocket
# the trades DayJournal picked: which it has, and those added with their captures
OR = os.path.join(D, "orders.csv")
with open(OR, "w", encoding="utf-8") as f:
	f.write("Símbolo,Lado,Tipo,Cantidad,Precio límite,Precio stop,Precio de ejecución,Estado,Comisión,Hora de emisión,Hora de cierre,ID de orden\n"
		"CME_MINI:MNQZ2026,Vender,Take Profit,2,26664.75,,,Canceladas,,2026-12-01 16:36:53,2026-12-01 16:37:05,3\n"
		"CME_MINI:MNQZ2026,Vender,Stop Loss,2,,26515.5,26516.5,Ejecutadas,2,2026-12-01 16:36:48,2026-12-01 16:37:05,2\n"
		"CME_MINI:MNQZ2026,Comprar,Mercado,2,,,26512,Ejecutadas,2,2026-12-01 16:36:44,2026-12-01 16:36:44,1\n")
check(tvops.kind(OR) == "orders" and tvops.kind(ES) == "trades", "a history of orders told from a list of trades")
ors, bad = tvops.read(OR)
check(len(ors) == 1 and (ors[0].price, ors[0].exitprice, ors[0].stop, ors[0].target) == (26512, 26516.5, 26515.5, 26664.75),
	"its trade, with its stop and target")
t = tvops.totrade(ors[0], rb)
check((t.pricestop, t.pricetp, t.tp, t.stop) == (26515.5, 26664.75, 4.5, 20.0),
	"made a trade with them (its stop moved past the entry: the usual one)")
check(t.type == "D" and t.notes == "(TV#1)", "paper trading is demo: " + t.type)
# Tradovate's Performance.csv: a row per trade, a short one sold first, money as $(1.40)
TD = os.path.join(D, "Performance.csv")
with open(TD, "w", encoding="utf-8") as f:
	f.write("symbol,_priceFormat,_priceFormatType,_tickSize,buyFillId,sellFillId,qty,buyPrice,sellPrice,pnl,"
		"boughtTimestamp,soldTimestamp,duration\n"
		"NNQZ6,-2,0,0.5,18012028092,18012028057,1,27503.00,27496.00,$(1.40),11/16/2026 18:05:23,11/16/2026 18:04:57,26sec\n"
		"NNQZ6,-2,0,0.5,18012028025,18012028036,2,29109.50,29126.50,$3.40,10/26/2026 08:01:31,10/26/2026 08:02:52,1min 20sec\n")
check(tvops.root("NNQZ6") == "MNQ", "the nano Nasdaq takes the micro's charts and data")
check(tvops.kind(TD) == "tradovate" and tvops.ispositions(TD), "Tradovate's trades told from TradingView's")
tds, bad = tvops.read(TD)
check(not bad and [(o.number, o.dir, o.at, o.price, o.exitprice, o.size, o.pnl) for o in tds] == [
	(1, 1, datetime(2026, 10, 26, 8, 1, 31), 29109.5, 29126.5, 2, 3.4),
	(2, -1, datetime(2026, 11, 16, 18, 4, 57), 27496.0, 27503.0, 1, -1.4)],
	"its trades in order, the short one entered when sold: " + str(tds))
t = tvops.totrade(tds[1], rb)
check((t.instrument, t.dir, t.timein, t.timeout, t.out, t.euros, t.type, t.notes) ==
	(rb.instrumentname("MNQ"), data.Dir.Short, tm(18, 4), tm(18, 5), -7.0, -1.4, "R", "(TDV#2)"),
	"made a real trade: " + str(t))
check(tvops.totrade(tvops.fromdict(tvops.todict(tds[1])), rb).type == "R"
	and tvops.totrade(tvops.fromdict(dict(tvops.todict(tds[1]), type="D")), rb).type == "D"
	and tvops.fromdict({k: v for k, v in tvops.todict(ors[0]).items() if k not in ("source", "type")}).ttype() == "D",
	"its type goes to RoadBook as sent, or by its source")
# files dropped together: the activity log gives TradingView's stops as
# the trades were entered; Orders.csv gives Tradovate's, the last ones
OP2 = os.path.join(D, "ops2.csv")
with open(OP2, "w", encoding="utf-8") as f:
	f.write("Símbolo,Número de operación,Tipo,Fecha y hora,Núm. de orden,Señal,Precio,Tamaño (cant.),"
		"Tamaño de la posición (valor),PyG netas EUR,Rentabilidad %,Comisión EUR,PyG acumuladas EUR,PyG acumuladas %\n"
		'CME_MINI:MNQZ2026,4,Salida en largo,"10 dic 2026, 07:54",3919110171,3919110171,26635.5,2,1,336.84,0.35,4,1,1\n'
		'CME_MINI:MNQZ2026,4,Entrada en largo,"10 dic 2026, 07:31",3919109305,3919109305,26542.75,2,1,336.84,0.35,4,1,1\n')
ACT = os.path.join(D, "activity.csv")
with open(ACT, "w", encoding="utf-8") as f:
	f.write("Hora,Тexto\n"	# with a Cyrillic T, as TradingView writes it
		"2026-12-10 07:54:08,Order 3919110171 for symbol CME_MINI:MNQZ2026 has been executed at price 26635.50 for 2 units\n"
		"2026-12-10 07:53:55,Modify position for symbol CME_MINI:MNQZ2026 with SL 26611.00 and TP 26634.50\n"
		"2026-12-10 07:31:58,Modify position for symbol CME_MINI:MNQZ2026 with SL 26507.25 and TP 26637.25\n"
		"2026-12-10 07:31:48,Modify position for symbol CME_MINI:MNQZ2026 with SL 26507.25\n"
		"2026-12-10 07:31:41,Order 3919109305 for symbol CME_MINI:MNQZ2026 has been executed at price 26542.75 for 2 units\n"
		"2026-12-10 07:24:26,Modify position for symbol CME_MINI:MNQZ2026 with SL 26545.00 and TP 26637.50\n")
PH = os.path.join(D, "Position History.csv")
with open(PH, "w", encoding="utf-8") as f:
	f.write("Position ID,Timestamp,Trade Date,Net Pos,Net Price,Bought,Avg. Buy,Sold,Avg. Sell,Account,Contract,Product,"
		"Product Description,_priceFormat,_priceFormatType,_tickSize,Pair ID,Buy Fill ID,Sell Fill ID,Paired Qty,"
		"Buy Price,Sell Price,P/L,Currency,Bought Timestamp,Sold Timestamp\n"
		"1,12/09/2026 08:28:39,2026-12-09,0,,1,26482.00,1,26502.00,2,NNQZ6,NNQ,x,-2,0,0.5,3,4,5,1,26482.00,26502.00,4.00,"
		"USD,12/09/2026 08:27:00,12/09/2026 08:28:39\n")
TO = os.path.join(D, "Orders.csv")
with open(TO, "w", encoding="utf-8") as f:
	f.write("orderId,Account,Order ID,B/S,Contract,Product,Product Description,avgPrice,filledQty,Fill Time,lastCommandId,"
		"Status,_priceFormat,_priceFormatType,_tickSize,spreadDefinitionId,Version ID,Timestamp,Date,Quantity,Text,Type,"
		"Limit Price,Stop Price,decimalLimit,decimalStop,Filled Qty,Avg Fill Price,decimalFillAvg,Venue,Notional Value,Currency\n"
		'1,2,1, Buy,NNQZ6,NNQ,x,26482.0,1,12/09/2026 08:27:00,1, Filled,-2,0,0.5,,1,12/09/2026 08:27:00,12/9/26,1,'
		'multibracket, Market,,,,,1,26482.00,26482.0,,"5,296.40",USD\n'
		'2,2,2, Sell,NNQZ6,NNQ,x,26502.0,1,12/09/2026 08:28:39,3, Filled,-2,0,0.5,,3,12/09/2026 08:27:00,12/9/26,1,'
		'multibracket, Limit,26502.00,,26502.0,,1,26502.00,26502.0,,"5,300.40",USD\n'
		'4,2,4, Sell,NNQZ6,NNQ,x,,,,5, Canceled,-2,0,0.5,,5,12/09/2026 08:27:30,12/9/26,1,'
		'multibracket, Stop,,26469.50,,26469.5,,,,,,USD\n')
check([tvops.kind(p) for p in (ACT, PH, TO)] == ["activity", "tradovate", "tdvorders"], "the files that add to the others told")
check(tvops.groups([ACT, TO, PH, OP2]) == [[OP2, ACT], [PH, TO]] and tvops.groups([ACT]) == [],
	"grouped by where they came from, the list of trades first; none without one")
a, bad, used = tvops.readall([OP2, ACT])
check(len(a) == 1 and (a[0].stop, a[0].target, a[0].stopfrom) == (26507.25, 26637.25, "first") and used == [OP2, ACT],
	"the stop of the activity log is the first after the entry, not the one it was moved to: " + str(a))
t = tvops.totrade(a[0], rb)
check((t.stop, t.pricestop, t.notes) == (35.5, 26507.25, "(TV#4)"), "made a trade with it")
h, bad, _ = tvops.readall([PH, TO])
check(len(h) == 1 and (h[0].dir, h[0].price, h[0].exitprice, h[0].pnl, h[0].stop, h[0].target, h[0].stopfrom) ==
	(1, 26482, 26502, 4.0, 26469.5, 26502, "last"), "Position History read, with the stop of Orders.csv: " + str(h))
t = tvops.totrade(h[0], rb)
check((t.stop, t.notes) == (12.5, "(TDV#1, last stop)"), "its trade says the stop may have moved: " + t.notes)
check(tvops.totrade(tvops.read(PH)[0][0], rb).stop == 20 and tvops.defstop("ESZ6") == 5
	and tvops.defstop("FX:EURUSD", 1.1) == 0.00083, "no stop known: 20 points for the Nasdaq, alike for others")
from PySide6.QtGui import QImage, QColor
cap = os.path.join(D, "cap.png")
img = QImage(330, 115, QImage.Format.Format_RGB32); img.fill(QColor("white")); img.save(cap)
items = [dict(tvops.todict(ors[0]), graph=cap), tvops.todict(ops[1])]
def ask(verb, r):
	"""a request as DayJournal sends it, with a socket of its own"""
	s = QLocalSocket()
	s.connectToServer(opswin.SERVER)
	s.waitForConnected(1000)
	s.write((applink.line(verb, r) + "\n").encode())
	s.flush()
	got = bytearray()
	for _ in range(100):
		app.processEvents()
		got.extend(bytes(s.readAll()))
		if b"\n" in got:
			break
		time.sleep(0.02)
	return applink.answerof(bytes(got).decode().strip())
check(ask("ping", None) == "ok" and ask("nonsense", None) == "failed", "it answers ping, and fails what it doesn't know")
got = ask("known", {"items": items})
check(got["known"][0] is None and got["known"][1] == new[0].trade, "RoadBook says which ones it has")
rb.save()
n0 = len(rb.trades)
got = ask("import", {"items": items, "setup": "ICT"})
t = rb.trades[-1]
check(got["added"] == [[1, t.trade]] and got["known"] == [[2, new[0].trade]] and got["saved"] and len(rb.trades) == n0 + 1,
	"those sent it hasn't are added, and saved: " + str(got))
check(len(t.graf) == 1 and os.path.exists(t.graf[0]) and t.setup == "ICT" and t.pricestop == 26515.5 and not rb.dirty,
	"with their captures, setup, stops and targets")
R2 = os.path.join(D, "rb2")
RoadBook.mknew(R2)
check(ask("open", {"roadbook": R2}) == "ok" and samepath(w.rb.dir, R2), "asked to open another roadbook, it does")
check(ask("open", {"roadbook": R}) == "ok" and samepath(w.rb.dir, R), "and back")
check(ask("open", {"roadbook": "/no/such/rb"}).get("error"), "not one that isn't")
rb = w.rb
got = ask("import", {"items": [dict(tvops.todict(ors[0]), at="2026-12-02T10:00:00", exitat="2026-12-02T10:05:00")]})
n0 = len(rb.trades) - 2
check(len(got["added"]) == 1, "another one added: " + str(got))
one = dict(tvops.todict(ors[0]), at="2026-12-03T10:00:00", exitat="2026-12-03T10:05:00", setup="Rebote", notes="entered late")
got = ask("import", {"items": [one], "roadbook": "/no/such/roadbook"})
check(got.get("error") and len(rb.trades) == n0 + 2, "not for another roadbook than the one open: " + str(got.get("error")))
got = ask("import", {"items": [one], "setup": "ICT", "roadbook": rb.dir})
t = rb.trades[-1]
check(len(got["added"]) == 1 and t.setup == "Rebote" and t.notes == "entered late (TV#1)",
	"each one with its own setup and notes")
feats = [f for f in rb.features if not f.setups or "Rebote" in f.setups]
check(feats, "the roadbook has features for the setup: " + str([f.feature for f in rb.features][:5]))
f0, f1 = feats[0].feature, feats[-1].feature
two = dict(one, at="2026-12-04T10:00:00", exitat="2026-12-04T10:05:00", notes=f"saw {f0} there", texts=f"{f1}\nOTE")
got = ask("import", {"items": [two], "roadbook": rb.dir})
t = rb.trades[-1]
check(len(got["added"]) == 1 and {f0, f1} <= set(t.has or ()),
	"with the features AutoFeatures finds in its notes and in the texts drawn: " + str(t.has))
win = opswin.openoperations(w, TD)
check(win is not None and win.table.rowCount() == 2 and win.typebox.currentData() == "R",
	"Tradovate's trades open to import, as real")
win.capbox.setChecked(False)
win.checkall(True)
win.typebox.setCurrentIndex(win.typebox.findData("D"))
n1 = len(rb.trades)
win.importchecked()
check(len(rb.trades) == n1 + 2 and all(t.type == "D" for t in rb.trades[n1:]),
	"the Type picked goes to all the trades imported")
win.close()
# edited in DayJournal (tradeedit.py there): leaving it there sends its capture and notes back
TD2 = os.path.join(D, "Performance2.csv")
with open(TD2, "w", encoding="utf-8") as f:
	f.write(open(TD).read().replace("10/26/2026", "12/01/2026").replace("11/16/2026", "12/02/2026"))
win = opswin.openoperations(w, TD2)
check(w.opswin is win and win.checks() == [False, False], "another one open, nothing checked")
o1 = win.ops[0]
at1 = tvops.tolocal(o1.at, win.zone()).timestamp()
got = ask("edited", {"trade": 1, "at": at1 + 3600, "graph": cap})
check(got.get("error"), "an edit of a trade that is not in the window is refused: " + str(got))
got = ask("edited", {"trade": 1, "at": int(at1), "graph": cap, "notes": f"saw {f0}", "texts": f1,
	"sl": o1.price - 10, "tp": o1.price + 40, "tf": "m1"})
check(got == {"ok": True} and win.checks() == [False, False] and win.table.item(0, opswin.GRAPHCOL).text() == "m1"
	and win.table.item(0, opswin.NOTESCOL).text() == f"saw {f0}", "left in DayJournal, it has its notes and capture, not checked")
win.table.item(0, 0).setCheckState(opswin.Qt.CheckState.Checked)
win.table.item(1, opswin.NOTESCOL).setText("typed here")
check(win.notes.get(2) == "typed here", "notes can be written in the window too")
got = ask("notes", {"trade": 2, "at": int(tvops.tolocal(win.ops[1].at, win.zone()).timestamp()), "notes": "from DJ"})
check(got == {"ok": True} and win.notes.get(2) == "from DJ" and win.table.item(1, opswin.NOTESCOL).text() == "from DJ"
	and win.checks() == [True, False], "notes written in DayJournal are kept")
win.notes[2] = "typed here"
win.capbox.setChecked(True)
n1 = len(rb.trades)
win.importchecked()
t = rb.trades[-1]
check(len(rb.trades) == n1 + 1 and t.notes == f"saw {f0} (TDV#1)" and len(t.graf) == 1 and os.path.exists(t.graf[0])
	and t.pricestop == o1.price - 10 and t.pricetp == o1.price + 40 and {f0, f1} <= set(t.has or ()) and t.type == "R",
	"imported with the capture made when edited, its notes, stop, target and features: " + str(t))
win.close()
# one the roadbook has: its checkbox only checks it, its notes can be written, and edited again it is updated
win = opswin.openoperations(w, TD2)
went = []
orig = opswin.djlink.goto
opswin.djlink.goto = lambda *a, **k: went.append(k) or None
win.table.setCurrentCell(1, 1)
win.table.setCurrentCell(0, 0)
check(len(went) == 1, "going to its checkbox doesn't show it in DayJournal")
opswin.djlink.goto = orig
known = rb.trades[-1]
check(win.table.item(0, opswin.RBCOL).text() == f"trade {known.trade}" and win.table.item(0, opswin.NOTESCOL).text() == f"saw {f0}"
	and win.table.item(0, opswin.NOTESCOL).flags() & opswin.Qt.ItemFlag.ItemIsEditable, "its notes are those in the roadbook, to edit")
cap2 = os.path.join(D, "cap2.png")
img.save(cap2)
n1 = len(rb.trades)
got = ask("edited", {"trade": 1, "at": int(at1), "graph": cap2, "notes": "better notes", "tf": "m1"})
check(got == {"ok": True} and not win.checks()[0], "edited again")
win.table.item(0, 0).setCheckState(opswin.Qt.CheckState.Checked)
win.table.item(0, opswin.SETUPCOL).setText("Rebote")
win.setupbox.setEditText("ICT")
check(win.setups.get(1) == "Rebote" and win.tradeof(win.ops[0]).setup == "Rebote" and win.tradeof(win.ops[1]).setup == "ICT"
	and win.table.item(1, opswin.SETUPCOL).text() == "ICT", "each one can have its own setup, else the one above the list")
win.editing = True	# DayJournal is editing one: Import Checked takes it as it is now
notes2 = []
fin, nts = opswin.djlink.finish, opswin.djlink.notes
opswin.djlink.finish = lambda end=False: {"trade": 1, "at": int(at1), "graph": cap2, "notes": "better notes", "tf": "m1"}
opswin.djlink.notes = lambda n, at, text: notes2.append((n, text))
win.table.setCurrentCell(1, 1)
win.table.item(1, opswin.NOTESCOL).setText("for DJ")
check(notes2 == [(2, "for DJ")], "notes written here for the one edited go to DayJournal's notes")
win.table.item(1, opswin.NOTESCOL).setText("")
win.importchecked()
check(len(rb.trades) == n1 and known.setup == "Rebote" and known.notes == "better notes (TDV#1)" and known.graf[0] == cap2 and rb.dirty and not win.checks()[0],
	"Import Checked updates its notes and graph, not added again: " + str((known.notes, known.graf)))
rb.save()
check(os.path.dirname(known.graf[0]) == gdir and os.path.exists(known.graf[0]), "its new graph goes in the roadbook when saved")
ended = []
opswin.djlink.finish = lambda end=False: ended.append(end)
win.close()
check(ended == [True], "closed, DayJournal stops editing them")
opswin.djlink.finish, opswin.djlink.notes = fin, nts
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
