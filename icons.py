#
# toolbar and menu icons. On macOS, New, Open, Save and Backup are the
# system's own icons, as in DayJournal; the rest (and those elsewhere)
# are Phosphor duotone icons (phosphoricons.com, MIT license, Copyright
# (c) 2023 Phosphor Icons), drawn in one color per button; the
# roadbooks' book is Lucide's.
#
import sys

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QStyle

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" '
	'fill="{color}">{body}</svg>')

BODIES = {
	"new": (  # file-plus
		'<path d="M208,88H152V32Z" opacity="0.2"/><path d="M213.66,82.34l-56-56A8'
		',8,0,0,0,152,24H56A16,16,0,0,0,40,40V216a16,16,0,0,0,16,16H200a16,16,0,0'
		',0,16-16V88A8,8,0,0,0,213.66,82.34ZM160,51.31,188.69,80H160ZM200,216H56V'
		'40h88V88a8,8,0,0,0,8,8h48V216Zm-40-64a8,8,0,0,1-8,8H136v16a8,8,0,0,1-16,'
		'0V160H104a8,8,0,0,1,0-16h16V128a8,8,0,0,1,16,0v16h16A8,8,0,0,1,160,152Z"'
		'/>'
	),
	"open": (  # folder-open
		'<path d="M208,88v24H69.77a8,8,0,0,0-7.59,5.47L32,208V64a8,8,0,0,1,8-8H93'
		'.33a8,8,0,0,1,4.8,1.6L128,80h72A8,8,0,0,1,208,88Z" opacity="0.2"/><path '
		'd="M245,110.64A16,16,0,0,0,232,104H216V88a16,16,0,0,0-16-16H130.67L102.9'
		'4,51.2a16.14,16.14,0,0,0-9.6-3.2H40A16,16,0,0,0,24,64V208a8,8,0,0,0,8,8H'
		'211.1a8,8,0,0,0,7.59-5.47l28.49-85.47A16.05,16.05,0,0,0,245,110.64ZM93.3'
		'4,64,123.2,86.4A8,8,0,0,0,128,88h72v16H69.77a16,16,0,0,0-15.18,10.94L40,'
		'158.7V64Zm112,136H43.1l26.67-80H232Z"/>'
	),
	"save": (  # floppy-disk
		'<path d="M216,83.31V208a8,8,0,0,1-8,8H176V152a8,8,0,0,0-8-8H88a8,8,0,0,0'
		'-8,8v64H48a8,8,0,0,1-8-8V48a8,8,0,0,1,8-8H172.69a8,8,0,0,1,5.65,2.34l35.'
		'32,35.32A8,8,0,0,1,216,83.31Z" opacity="0.2"/><path d="M219.31,72,184,36'
		'.69A15.86,15.86,0,0,0,172.69,32H48A16,16,0,0,0,32,48V208a16,16,0,0,0,16,'
		'16H208a16,16,0,0,0,16-16V83.31A15.86,15.86,0,0,0,219.31,72ZM168,208H88V1'
		'52h80Zm40,0H184V152a16,16,0,0,0-16-16H88a16,16,0,0,0-16,16v56H48V48H172.'
		'69L208,83.31ZM160,72a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h56A8,8,0,0,1,160,72'
		'Z"/>'
	),
	"saveas": (  # floppy-disk-back
		'<path d="M208,40H176V80a8,8,0,0,1-8,8H88a8,8,0,0,1-8-8V40.73a8,8,0,0,0-2'
		'.34,1.61L42.34,77.66A8,8,0,0,0,40,83.31V208a8,8,0,0,0,8,8H208a8,8,0,0,0,'
		'8-8V48A8,8,0,0,0,208,40ZM128,184a32,32,0,1,1,32-32A32,32,0,0,1,128,184Z"'
		' opacity="0.2"/><path d="M208,32H83.31A15.86,15.86,0,0,0,72,36.69L36.69,'
		'72A15.86,15.86,0,0,0,32,83.31V208a16,16,0,0,0,16,16H208a16,16,0,0,0,16-1'
		'6V48A16,16,0,0,0,208,32ZM88,48h80V80H88ZM208,208H48V83.31l24-24V80A16,16'
		',0,0,0,88,96h80a16,16,0,0,0,16-16V48h24Zm-80-96a40,40,0,1,0,40,40A40,40,'
		'0,0,0,128,112Zm0,64a24,24,0,1,1,24-24A24,24,0,0,1,128,176Z"/>'
	),
	"backup": (  # archive
		'<path d="M216,96v96a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V96Z" '
		'opacity="0.2"/><path d="M224,48H32A16,16,0,0,0,16,64V88a16,16,0,0,0,16,1'
		'6v88a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V104a16,16,0,0,0,16-16V64A16'
		',16,0,0,0,224,48ZM208,192H48V104H208ZM224,88H32V64H224V88ZM96,136a8,8,0,'
		'0,1,8-8h48a8,8,0,0,1,0,16H104A8,8,0,0,1,96,136Z"/>'
	),
	"recent": (  # clock-counter-clockwise
		'<path d="M216,128a88,88,0,1,1-88-88A88,88,0,0,1,216,128Z" '
		'opacity="0.2"/><path d="M136,80v43.47l36.12,21.67a8,8,0,0,1-8.24,13.72l-'
		'40-24A8,8,0,0,1,120,128V80a8,8,0,0,1,16,0Zm-8-48A95.44,95.44,0,0,0,60.08'
		',60.15C52.81,67.51,46.35,74.59,40,82V64a8,8,0,0,0-16,0v40a8,8,0,0,0,8,8H'
		'72a8,8,0,0,0,0-16H49c7.15-8.42,14.27-16.35,22.39-24.57a80,80,0,1,1,1.66,'
		'114.75,8,8,0,1,0-11,11.64A96,96,0,1,0,128,32Z"/>'
	),
	"graphics": (  # chart-line-up
		'<path d="M224,64V208H32V48H208A16,16,0,0,1,224,64Z" opacity="0.2"/><path'
		' d="M232,208a8,8,0,0,1-8,8H32a8,8,0,0,1-8-8V48a8,8,0,0,1,16,0V156.69l50.'
		'34-50.35a8,8,0,0,1,11.32,0L128,132.69,180.69,80H160a8,8,0,0,1,0-16h40a8,'
		'8,0,0,1,8,8v40a8,8,0,0,1-16,0V91.31l-58.34,58.35a8,8,0,0,1-11.32,0L96,12'
		'3.31l-56,56V200H224A8,8,0,0,1,232,208Z"/>'
	),
	"filter": (  # funnel
		'<path d="M221.9,61.38,152,136v58.65a8,8,0,0,1-3.56,6.66l-32,21.33A8,8,0,'
		'0,1,104,216V136L34.1,61.38A8,8,0,0,1,40,48H216A8,8,0,0,1,221.9,61.38Z" '
		'opacity="0.2"/><path d="M230.6,49.53A15.81,15.81,0,0,0,216,40H40A16,16,0'
		',0,0,28.19,66.76l.08.09L96,139.17V216a16,16,0,0,0,24.87,13.32l32-21.34A1'
		'6,16,0,0,0,160,194.66V139.17l67.74-72.32.08-.09A15.8,15.8,0,0,0,230.6,49'
		'.53ZM40,56h0Zm106.18,74.58A8,8,0,0,0,144,136v58.66L112,216V136a8,8,0,0,0'
		'-2.16-5.47L40,56H216Z"/>'
	),
	"stats": (  # chart-bar
		'<path d="M208,40V208H152V40Z" opacity="0.2"/><path d="M224,200h-8V40a8,8'
		',0,0,0-8-8H152a8,8,0,0,0-8,8V80H96a8,8,0,0,0-8,8v40H48a8,8,0,0,0-8,8v64H'
		'32a8,8,0,0,0,0,16H224a8,8,0,0,0,0-16ZM160,48h40V200H160ZM104,96h40V200H1'
		'04ZM56,144H88v56H56Z"/>'
	),
	"find": (  # magnifying-glass
		'<path d="M192,112a80,80,0,1,1-80-80A80,80,0,0,1,192,112Z" '
		'opacity="0.2"/><path d="M229.66,218.34,179.6,168.28a88.21,88.21,0,1,0-11'
		'.32,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72'
		'.08,72.08,0,0,1,40,112Z"/>'
	),
	"quit": (  # sign-out
		'<path d="M224,56V200a16,16,0,0,1-16,16H48V40H208A16,16,0,0,1,224,56Z" '
		'opacity="0.2"/><path d="M120,216a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V40a8,8,0'
		',0,1,8-8h64a8,8,0,0,1,0,16H56V208h56A8,8,0,0,1,120,216Zm109.66-93.66-40-'
		'40a8,8,0,0,0-11.32,11.32L204.69,120H112a8,8,0,0,0,0,16h92.69l-26.35,26.3'
		'4a8,8,0,0,0,11.32,11.32l40-40A8,8,0,0,0,229.66,122.34Z"/>'
	),
}

COLORS = {
	"new": "#23965a", "open": "#d08c00", "save": "#2a6fdb", "saveas": "#2a6fdb",
	"backup": "#7a50c8", "recent": "#178b8b", "book": "#b5562a", "graphics": "#d0453a",
	"filter": "#c07a00", "stats": "#2a6fdb", "find": "#56606b", "quit": "#c0392b",
}

# the roadbooks' buttons: Lucide's notebook-pen (lucide.dev, ISC license)
LUCIDE = {
	"book": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
		'stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'
		'<path d="M13.4 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7.4"/>'
		'<path d="M2 6h4M2 10h4M2 14h4M2 18h4"/>'
		'<path d="M21.378 5.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854'
		'l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z"/></svg>',
}

# the system's icons used instead on macOS, where they look native
SP = QStyle.StandardPixmap
SYSTEM = {"new": SP.SP_FileIcon, "open": SP.SP_DirOpenIcon,
	"save": SP.SP_DialogSaveButton, "backup": SP.SP_DriveHDIcon}

_cache = {}

def icon(name, color=None):
	"""the named icon as a QIcon, drawn at a few sizes"""
	if color is None and sys.platform == "darwin" and name in SYSTEM:
		ic = QApplication.style().standardIcon(SYSTEM[name])
		if not ic.isNull():
			return ic
	color = color or COLORS.get(name, "#444444")
	key = (name, color)
	if key in _cache:
		return _cache[key]
	if name in LUCIDE:
		svg = LUCIDE[name].format(color=color)
	else:
		svg = SVG.format(color=color, body=BODIES[name])
	r = QSvgRenderer(QByteArray(svg.encode()))
	ic = QIcon()
	for size in (16, 24, 32, 48, 64):
		pm = QPixmap(size, size)
		pm.fill(Qt.GlobalColor.transparent)
		p = QPainter(pm)
		p.setRenderHint(QPainter.RenderHint.Antialiasing)
		r.render(p, QRectF(0, 0, size, size))
		p.end()
		ic.addPixmap(pm)
	_cache[key] = ic
	return ic
