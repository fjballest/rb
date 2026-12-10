#
# The files macOS asks the app to open: Open With in Finder, a drop on the
# Dock icon, or `open -a App file` (how the Share menu's shortcuts send a
# capture, see bin/mkshare). Qt turns each into a QFileOpenEvent on the
# application, the first ones even before the window shows; they are
# gathered for a moment and handed over together, once the app runs.
#
# A click on the Dock icon while the app runs (reopen, which Qt turns into
# an ApplicationStateChange to active, sent on every click) calls reopen,
# when given, so the app can bring a window to the front or open one.
#
import os
from PySide6.QtCore import QEvent, QObject, Qt, QTimer

class Opener(QObject):
	"""calls handle(paths) with the files the system asks app to open,
	and reopen() when the app is made active (a click on its Dock icon)"""
	def __init__(self, app, handle, reopen=None):
		super().__init__(app)
		self.app = app
		self.handle = handle
		self.reopen = reopen
		self.paths = []
		self.timer = QTimer(self)
		self.timer.setSingleShot(True)
		self.timer.setInterval(300)	# the files of one request come one by one
		self.timer.timeout.connect(self.flush)
		app.installEventFilter(self)

	def eventFilter(self, obj, ev):
		if ev.type() == QEvent.Type.FileOpen:
			p = ev.file()
			if p and os.path.isfile(p) and p not in self.paths:
				self.paths.append(p)
				self.timer.start()
			return True
		if (ev.type() == QEvent.Type.ApplicationStateChange and obj is self.app
				and self.reopen is not None and self.app.applicationState() == Qt.ApplicationState.ApplicationActive):
			QTimer.singleShot(0, self.reopen)	# after the event, as the app becomes active
		return False

	def flush(self):
		paths, self.paths = self.paths, []
		if paths:
			self.handle(paths)
