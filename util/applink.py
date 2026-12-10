#
# How RoadBook and DayJournal talk: a request is one line of text, a verb
# and, after a space, its arguments as a JSON object; the answer is one
# line too ("ok", "failed", or a JSON object). Each app listens on a local
# socket named after it (DJ, RB). When the app asked is not running, it is
# started and asked once it listens: there is no other way in (no
# arguments on its command line). To try it by hand on macOS or Linux:
#
#	echo 'ping' | nc -U $TMPDIR/rb3		(the socket's path varies)
#
# Verbs DayJournal answers: goto, show, data and news (the last from its
# helper in the menu bar, bgfeed.py). RoadBook's: known, import, open, show.
# Every app answers ping with ok.
#
import json
import os
import shutil
import subprocess
import sys

DJ = "dayjournal3"	# DayJournal's socket and app (dayjournal3.app on macOS)
RB = "rb3"			# RoadBook's

def line(verb, args=None):
	"""the request for verb with args (a dict), as sent"""
	return verb + (" " + json.dumps(args, ensure_ascii=False) if args is not None else "")

def parse(text):
	"""(verb, args) of request text, or (None, None) if it is not one"""
	text = (text or "").strip()
	if not text:
		return None, None
	verb, _, rest = text.partition(" ")
	if not verb.isalpha():
		return None, None
	if not rest.strip():
		return verb, {}
	try:
		args = json.loads(rest)
	except ValueError:
		return None, None
	return (verb, args) if isinstance(args, dict) else (None, None)

def answerof(text):
	"""the answer in text: a dict for a JSON object, else the text"""
	if text and text.startswith("{"):
		try:
			return json.loads(text)
		except ValueError:
			pass
	return text

def serve(name, parent, handle):
	"""listen on socket name for requests, answering each with
	handle(verb, args): a string, a dict (sent as JSON) or None ("ok");
	what it raises is answered as {"error": why}. The server, or None if
	another one listens there"""
	from PySide6.QtNetwork import QLocalServer, QLocalSocket
	probe = QLocalSocket()
	probe.connectToServer(name)
	if probe.waitForConnected(200):
		probe.abort()
		return None
	QLocalServer.removeServer(name)	# one left by an app that crashed
	srv = QLocalServer(parent)
	if not srv.listen(name):
		return None

	def answer(text):
		verb, args = parse(text)
		if verb is None:
			return "failed"
		if verb == "ping":
			return "ok"
		try:
			got = handle(verb, args)
		except Exception as e:	# a bug: told, not hidden
			import traceback
			traceback.print_exc()
			got = {"error": f"{verb}: {e}"}
		if got is None:
			return "ok"
		return json.dumps(got, ensure_ascii=False) if isinstance(got, dict) else str(got)

	def accept():
		while srv.hasPendingConnections():
			s = srv.nextPendingConnection()
			buf = bytearray()

			def read(s=s, buf=buf):
				buf.extend(bytes(s.readAll()))
				if b"\n" not in buf:
					return
				text = bytes(buf).split(b"\n")[0].decode("utf-8", "replace")
				s.write((answer(text) + "\n").encode("utf-8"))
				s.flush()
				s.disconnectFromServer()
			s.readyRead.connect(read)
	srv.newConnection.connect(accept)
	return srv

def ask(name, verb, args=None, wait=30000):
	"""send the request to the app listening on name, waiting wait ms for
	its answer (see answerof); None when none listens or it didn't answer"""
	from PySide6.QtCore import QElapsedTimer
	from PySide6.QtNetwork import QLocalSocket
	s = QLocalSocket()
	s.connectToServer(name)
	if not s.waitForConnected(1000):
		return None
	s.write((line(verb, args) + "\n").encode("utf-8"))
	s.flush()
	s.waitForBytesWritten(1000)
	got = bytearray()
	clock = QElapsedTimer()
	clock.start()
	while b"\n" not in got and clock.elapsed() < wait and s.state() == QLocalSocket.LocalSocketState.ConnectedState:
		if s.waitForReadyRead(200):
			got.extend(bytes(s.readAll()))
	got.extend(bytes(s.readAll()))
	s.abort()
	text = bytes(got).decode("utf-8", "replace").strip()
	return answerof(text) if text else None

def up(name):
	"""whether an app listens on name"""
	return ask(name, "ping", None, 3000) == "ok"

def command(app):
	"""how to start app here: [program, args...], or None when it is not
	installed where it can be started"""
	if sys.platform == "darwin":
		for d in ("/Applications", os.path.expanduser("~/Applications")):
			if os.path.isdir(os.path.join(d, app + ".app")):
				return ["open", "-a", app]
		return None
	p = shutil.which(app)
	return [p] if p else None

def start(name, cmd, wait=60000):
	"""start the app with cmd and wait until it listens on name: whether it does"""
	from PySide6.QtCore import QElapsedTimer, QThread
	from PySide6.QtWidgets import QApplication
	try:
		subprocess.Popen(cmd, close_fds=True)
	except OSError as e:
		print(f"applink: can't start {cmd}: {e}", file=sys.stderr)
		return False
	clock = QElapsedTimer()
	clock.start()
	while clock.elapsed() < wait:
		if up(name):
			return True
		QApplication.processEvents()
		QThread.msleep(250)
	return False

def call(name, verb, args=None, wait=30000, cmd=None, app=None):
	"""ask, starting the app (with cmd, else command(app)) when it is not
	running: its answer, or {"error": why}"""
	got = ask(name, verb, args, wait)
	if got is not None:
		return got
	cmd = cmd or (command(app) if app else None)
	if not cmd:
		return {"error": f"{app or name} is not running, and it is not installed where it can be started from here."}
	if not start(name, cmd):
		return {"error": f"{app or name} did not start."}
	got = ask(name, verb, args, wait)
	return got if got is not None else {"error": f"{app or name} did not answer."}
