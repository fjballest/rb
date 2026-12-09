#
# toolbar and menu icons, drawn from small inline SVGs so they look
# the same on every platform and stay sharp on high dpi screens
#
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# two tone: a stroke in the icon's color over a light fill (T) of it
STROKE = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'''
T = 'fill="{color}" fill-opacity="0.2"'
W = 'fill="#ffffff"'

BODIES = {
	"new": f'<path {T} d="M14 2.5H6.5a2 2 0 0 0-2 2v15a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V8z"/>'
		f'<path {W} d="M14 2.5V8h5.5z"/><path d="M12 11.5v6M9 14.5h6"/>',
	"open": f'<path {T} d="M3 18V6a1.5 1.5 0 0 1 1.5-1.5h4.2l2 2h7.8A1.5 1.5 0 0 1 20 8v2"/>'
		f'<path {T} d="M3 18l2.6-6.6A1.5 1.5 0 0 1 7 10.5h14a1 1 0 0 1 .9 1.4L19.4 18'
		'a1.5 1.5 0 0 1-1.4 1H4a1 1 0 0 1-1-1z"/>',
	"save": f'<path {T} d="M5 3h11.5L21 7.5V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/>'
		f'<path {W} d="M7.5 3v4.5h7V3"/><rect {W} x="6.5" y="12.5" width="11" height="8.5" rx="1"/>'
		'<path d="M9 15.5h6M9 18h4"/>',
	"saveas": f'<path {T} d="M12 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11.5L21 7.5V11"/>'
		f'<path {W} d="M7.5 3v4.5h7V3"/><path d="M7 21v-6h5"/>'
		f'<path {W} d="M20 13.5l1.8 1.8-5.8 5.8H14.2v-1.8z"/>',
	"backup": f'<rect {T} x="2.5" y="3.5" width="19" height="5" rx="1.2"/>'
		f'<path {T} d="M4.5 8.5V19a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V8.5"/>'
		'<path d="M12 11.5v6M9.5 15l2.5 2.5 2.5-2.5"/>',
	"recent": f'<circle {T} cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
	"book": f'<path {T} d="M4 19V4.5A2.5 2.5 0 0 1 6.5 2H20v15H6.5A2.5 2.5 0 0 0 4 19.5z"/>'
		f'<path {W} d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20v5H6.5A2.5 2.5 0 0 1 4 19.5z"/>'
		'<path d="M9 7h7M9 10.5h5"/>',
	"graphics": f'<rect {T} x="2.5" y="4" width="19" height="16" rx="2"/>'
		'<path d="M6 16l3.5-4.5 3 2.5 5-6.5"/><circle cx="17.5" cy="7.5" r=".6"/>',
	"filter": f'<path {T} d="M3 4h18l-7 8.5V18l-4 2.5v-8z"/>',
	"stats": f'<rect {T} x="4" y="11" width="4" height="9" rx="1"/>'
		f'<rect {T} x="10" y="4" width="4" height="16" rx="1"/>'
		f'<rect {T} x="16" y="8" width="4" height="12" rx="1"/><path d="M2 20.5h20"/>',
	"find": f'<circle {T} cx="10.5" cy="10.5" r="6.5"/><path d="M21 21l-5.5-5.5"/>',
	"quit": f'<path {T} d="M14 3H5.5A1.5 1.5 0 0 0 4 4.5v15A1.5 1.5 0 0 0 5.5 21H14"/>'
		'<path d="M16 16.5l4.5-4.5L16 7.5M20.5 12H9.5"/>',
}

COLORS = {
	"new": "#23965a", "open": "#d08c00", "save": "#2a6fdb", "saveas": "#2a6fdb",
	"backup": "#7a50c8", "recent": "#178b8b", "book": "#b5562a", "graphics": "#d0453a",
	"filter": "#c07a00", "stats": "#2a6fdb", "find": "#56606b", "quit": "#c0392b",
}

_cache = {}

def icon(name, color=None):
	"""the named icon as a QIcon, drawn at a few sizes"""
	color = color or COLORS.get(name, "#444444")
	key = (name, color)
	if key in _cache:
		return _cache[key]
	body = BODIES[name].replace("{color}", color)
	svg = STROKE.format(color=color, body=body)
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
