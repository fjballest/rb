#
# The charts of the statistics window (statswin.py), with Qt Charts: a
# line plot kept at an aspect ratio (XYPlotWidget), bars (XYBarWidget),
# stacked bars (XYStackBarWidget) and a pie (PieWidget).
#
from PySide6.QtCharts import (
	QBarCategoryAxis, QBarSeries, QBarSet, QCategoryAxis, QChart, QChartView, QLineSeries, QPieSeries,
	QStackedBarSeries, QValueAxis,
)
from PySide6.QtCore import QMargins, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QGraphicsSimpleTextItem, QVBoxLayout, QWidget

def labelsat(n, most=9) -> list[int]:
	"""the indices of n points to label: at most about most of them, evenly
	spaced, always the first and the last"""
	if n <= 0:
		return []
	if n <= most:
		return list(range(n))
	step = (n - 1) / (most - 1)
	return sorted({round(k * step) for k in range(most)} | {0, n - 1})

class AspectRatioWidget(QWidget):
	def __init__(self, child: QWidget, aspect_ratio: float, parent=None):
		super().__init__(parent)
		self._child = child
		self._aspect_ratio = aspect_ratio
		self._child.setParent(self)

	def resizeEvent(self, event):
		w = self.width()
		h = self.height()

		# Compute the largest size that fits while preserving aspect ratio
		if w / h > self._aspect_ratio:
			new_h = h
			new_w = int(h * self._aspect_ratio)
		else:
			new_w = w
			new_h = int(w / self._aspect_ratio)

		x = (w - new_w) // 2
		y = (h - new_h) // 2

		self._child.setGeometry(x, y, new_w, new_h)

class XYPlotWidget(QWidget):
	def __init__(self, title: str = "", aspect_ratio: float | None = None, parent=None):
		super().__init__(parent)

		# --- Chart & series ---
		self._series = QLineSeries()
		self._chart = QChart()
		self._chart.addSeries(self._series)
		self._chart.setTitle(title)
		self._chart.legend().hide()

		# --- Axes ---
		# labels only at some points, the first and last among them (labelsat)
		self._axis_x = QCategoryAxis()
		self._axis_x.setLabelsPosition(QCategoryAxis.AxisLabelsPosition.AxisLabelsPositionOnValue)
		self._axis_y = QValueAxis()

		self._chart.addAxis(self._axis_x, Qt.AlignmentFlag.AlignBottom)
		self._chart.addAxis(self._axis_y, Qt.AlignmentFlag.AlignLeft)

		self._series.attachAxis(self._axis_x)
		self._series.attachAxis(self._axis_y)

		# --- View ---
		self._view = QChartView(self._chart)
		self._view.setRenderHint(QPainter.RenderHint.Antialiasing)
		# --- Optional aspect ratio enforcement ---
		if aspect_ratio is not None:
			self._container = AspectRatioWidget(self._view, aspect_ratio, self)
			layout = QVBoxLayout(self)
			layout.setContentsMargins(0, 0, 0, 0)
			layout.addWidget(self._container)
		else:
			layout = QVBoxLayout(self)
			layout.setContentsMargins(0, 0, 0, 0)
			layout.addWidget(self._view)
		self._last_value_label = QGraphicsSimpleTextItem(self._chart)
		font = QFont()
		font.setPointSize(11)
		font.setBold(True)
		self._last_value_label.setFont(font)
		self._last_value_label.setVisible(False)
		#self._chart.scene().addItem(self._last_value_label)

	# ----------------------------
	# Public API
	# ----------------------------

	def set_data(self, x_labels: list[str], y_values: list[float]):
		"""
		Update the plot with new data.
		x_labels: list of strings
		y_values: list of floats
		"""

		if len(x_labels) != len(y_values):
			raise ValueError("x_labels and y_values must have the same length")

		# Clear old data
		self._series.clear()
		for lbl in self._axis_x.categoriesLabels():
			self._axis_x.remove(lbl)

		# Append new data
		for i, y in enumerate(y_values):
			self._series.append(i, y)

		n = len(x_labels)
		self._axis_x.setRange(0, max(n - 1, 1))
		used = set()
		for i in labelsat(n):
			lbl = str(x_labels[i])
			while lbl in used:	# the axis wants them all different
				lbl += " "
			used.add(lbl)
			self._axis_x.append(lbl, i)
		self._axis_x.setStartValue(0)
		self._axis_x.setLabelsAngle(0)
		self._chart.setMargins(QMargins(10, 10, 10, 10))
		self._axis_x.setGridLineVisible(False)
		# Auto-scale Y axis
		if y_values:
			min_y = min(y_values)
			max_y = max(y_values)
			padding = (max_y - min_y) * 0.1 or 1.0
			self._axis_y.setRange(min_y - padding, max_y + padding)

		if y_values:
			self._last_value_label.setText(f"{y_values[-1]:.1f}")
			QTimer.singleShot(0, self, self._update_last_value_label)	# not once it is gone

	def _update_last_value_label(self):
		if self._series.count() == 0:
			self._last_value_label.setVisible(False)
			return

		last_point = self._series.at(self._series.count() - 1)

		pos = self._chart.mapToPosition(last_point, self._series)

		self._last_value_label.setPos(
			pos.x() - 40,
			pos.y() - 12
		)
		self._last_value_label.setVisible(True)


	def resizeEvent(self, event):
		super().resizeEvent(event)
		self._update_last_value_label()

class XYBarWidget(QWidget):
	def __init__(self, title: str = "", parent=None):
		super().__init__(parent)

		# --- Chart ---
		self._chart = QChart()
		self._chart.setTitle(title)
		self._chart.legend().hide()

		# --- Series ---
		self._bar_set = QBarSet("")
		self._series = QBarSeries()
		self._series.append(self._bar_set)
		self._chart.addSeries(self._series)
		self._series.setLabelsPosition(QBarSeries.LabelsPosition.LabelsOutsideEnd)
		self._series.setLabelsVisible(True)
		self._bar_set.setLabelColor(QColor("black"))
		# --- Axes ---
		self._axis_x = QBarCategoryAxis()
		self._axis_y = QValueAxis()
		self._axis_y.setLabelFormat("%.2f")

		self._chart.addAxis(self._axis_x, Qt.AlignmentFlag.AlignBottom)
		self._chart.addAxis(self._axis_y, Qt.AlignmentFlag.AlignLeft)
		self._series.attachAxis(self._axis_x)
		self._series.attachAxis(self._axis_y)

		# Disable vertical grid lines
		self._axis_x.setGridLineVisible(False)
		self._axis_x.setMinorGridLineVisible(False)

		# --- View ---
		self._view = QChartView(self._chart)
		self._view.setRenderHint(QPainter.RenderHint.Antialiasing)

		# --- Layout ---
		layout = QVBoxLayout(self)
		layout.setContentsMargins(0, 0, 0, 0)
		layout.addWidget(self._view)

	# ----------------------------
	# Public API
	# ----------------------------

	def set_data(self, x_labels: list[str], y_values: list[float]):
		if len(x_labels) != len(y_values):
			raise ValueError("x_labels and y_values must have the same length")

		self._bar_set.remove(0, self._bar_set.count())
		self._axis_x.clear()

		for y in y_values:
			self._bar_set.append(int(y))
		# Downsample / rotate labels if crowded
		if len(x_labels) > 10 or (len(x_labels)>0 and len(x_labels[0]) > 5):
			display_labels = x_labels
			self._axis_x.setLabelsAngle(90)
			self._chart.setMargins(QMargins(10, 10, 10, 30))
		else:
			display_labels = x_labels
			self._axis_x.setLabelsAngle(0)
			self._chart.setMargins(QMargins(10, 10, 10, 10))

		self._axis_x.append(display_labels)

		# Auto-scale Y axis
		if y_values:
			min_y = min(y_values)
			max_y = max(y_values)
			padding = (max_y - min_y) * 0.1 or 1.0
			self._axis_y.setRange(min_y - padding, max_y + padding)

class XYStackBarWidget(QWidget):
	def __init__(self, labels: list[str], title: str = "", parent=None, colors=None):
		super().__init__(parent)

		# --- Chart ---
		self._chart = QChart()
		self._chart.setTitle(title)
		self._chart.legend().hide()
		self._labels = labels

		# --- Series ---
		self._bar_sets = [QBarSet(i) for i in labels]
		self._series = QStackedBarSeries()
		for bs in self._bar_sets:
			self._series.append(bs)
		self._chart.addSeries(self._series)
		self._series.setLabelsPosition(QBarSeries.LabelsPosition.LabelsOutsideEnd)
		self._series.setLabelsVisible(True)
		for i, bs in enumerate(self._bar_sets):
			bs.setLabelColor(QColor("black"))
			if colors:
				bs.setColor(QColor(colors[i]))
		# --- Axes ---
		self._axis_x = QBarCategoryAxis()
		self._axis_y = QValueAxis()
		self._axis_y.setLabelFormat("%.2f")

		self._chart.addAxis(self._axis_x, Qt.AlignmentFlag.AlignBottom)
		self._chart.addAxis(self._axis_y, Qt.AlignmentFlag.AlignLeft)
		self._series.attachAxis(self._axis_x)
		self._series.attachAxis(self._axis_y)

		# Disable vertical grid lines
		self._axis_x.setGridLineVisible(False)
		self._axis_x.setMinorGridLineVisible(False)

		# --- View ---
		self._view = QChartView(self._chart)
		self._view.setRenderHint(QPainter.RenderHint.Antialiasing)

		# --- Layout (with optional aspect ratio) ---
		layout = QVBoxLayout(self)
		layout.setContentsMargins(0, 0, 0, 0)
		layout.addWidget(self._view)

	# ----------------------------
	# Public API
	# ----------------------------

	def set_data(self, x_labels: list[str], y_values: list[list[float]]):
		if len(y_values) != len(self._bar_sets):
			raise ValueError("wrong number of y series")
		for ys in y_values:
			if len(x_labels) != len(ys):
				raise ValueError("x_labels and y_values must have the same length")

		self._axis_x.clear()

		for i, ys in enumerate(y_values):
			self._bar_sets[i].remove(0, self._bar_sets[i].count())
			for y in ys:
				self._bar_sets[i].append(int(y))
		# Downsample / rotate labels if crowded
		if len(x_labels) > 10 or (len(x_labels)>0 and len(x_labels[0]) > 5):
			display_labels = x_labels
			self._axis_x.setLabelsAngle(90)
			self._chart.setMargins(QMargins(10, 10, 10, 30))
		else:
			display_labels = x_labels
			self._axis_x.setLabelsAngle(0)
			self._chart.setMargins(QMargins(10, 10, 10, 10))

		self._axis_x.append(display_labels)

		# Auto-scale Y axis
		if y_values:
			min_y = min(y_values[0])
			max_y = max(y_values[0])
			for ys in y_values[1:]:
				min_y1 = min(ys)
				min_y = min(min_y, min_y1)
				max_y1 = max(ys)
				max_y += max(max_y, max_y1)
			min_y = 0
			padding = (max_y - min_y) * 0.1 or 1.0
			self._axis_y.setRange(min_y - padding, max_y + padding)

class PieWidget(QWidget):
	def __init__(self, labels: list[str], vals: list[float],
			title: str = "", parent=None, colors=None):
		super().__init__(parent)

		# --- Chart ---
		self._chart = QChart()
		self._chart.setTitle(title)
		self._chart.legend().hide()
		self._labels = labels
		self._vals = vals

		# --- Series ---
		self._series = QPieSeries()
		self._series.setHoleSize(0.3)
		for i, lbl in enumerate(labels):
			sl = self._series.append(lbl, vals[i])
			sl.setLabelVisible()
			sl.setLabel(f"{vals[i]:.0f} {lbl}")
			if colors is not None:
				sl.setColor(colors[i])
		self._chart.addSeries(self._series)
		self._series.setLabelsVisible(True)

		# --- View ---
		self._view = QChartView(self._chart)
		self._view.setRenderHint(QPainter.RenderHint.Antialiasing)

		# --- Layout (with optional aspect ratio) ---

		layout = QVBoxLayout(self)
		layout.setContentsMargins(0, 0, 0, 0)
		layout.addWidget(self._view)

	# ----------------------------
	# Public API
	# ----------------------------

	def set_data(self, labels: list[str], vals: list[float]):
		self._labels = labels
		self._vals = vals
		self._series.clear()
		for i, lbl in enumerate(labels):
			self._series.append(lbl, vals[i])
