#
# The files macOS asks the app to open: Open With in Finder, a drop on the
# Dock icon, or `open -a App file` (how the Share menu's shortcuts send a
# capture, see bin/mkshare). Qt turns each into a QFileOpenEvent on the
# application, the first ones even before the window shows; they are
# gathered for a moment and handed over together, once the app runs.
#
import os
from PySide6.QtCore import QEvent, QObject, QTimer

class Opener(QObject):
	"""calls handle(paths) with the files the system asks app to open"""
	def __init__(self, app, handle):
		super().__init__(app)
		self.handle = handle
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
		return False

	def flush(self):
		paths, self.paths = self.paths, []
		if paths:
			self.handle(paths)
