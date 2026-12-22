# The cursor says the app is busy (both apps use it the same way):
#
#	with busy():		# work that holds the app until it ends
#		...
#
#	wait = Busy(self)	# work going on in the background (the OCR)
#	...			# and later, when it ends, or is stopped:
#	wait.done()		# or the last step done in a with wait:
#
# Both stack on Qt's override cursor, so they nest.
from contextlib import contextmanager

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


@contextmanager
def busy():
	"""the wait cursor while the block runs, put back however it ends"""
	QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
	try:
		yield
	finally:
		QApplication.restoreOverrideCursor()


class Busy:
	"""the busy cursor (the arrow with a spinner: the app still works)
	from now until done(), for work going on in the background. done()
	may be called more than once; owner (a QObject) going away calls it"""

	def __init__(self, owner=None):
		QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
		self.on = True
		if owner is not None:
			owner.destroyed.connect(lambda *_: self.done())

	def done(self):
		if self.on:
			self.on = False
			QApplication.restoreOverrideCursor()

	def __enter__(self):
		return self

	def __exit__(self, *_):
		self.done()
