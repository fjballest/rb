#
# OCR of images with easyocr, run in a process of its own (see
# ocrworker.py). The engine is loaded on first use, because it takes a
# while to start.
#
#	python3 ocr.py image.png...	prints the texts read
#
import json
import sys

LANGS = ["es", "en"]
_reader = None

def reader():
	global _reader
	if _reader is None:
		import easyocr
		try:
			_reader = easyocr.Reader(LANGS, verbose=False)
		except Exception as e:
			print("ocr: falling back to english:", e, file=sys.stderr)
			_reader = easyocr.Reader(["en"], verbose=False)
	return _reader

def readboxes(path):
	"""the texts in the image at path, as [(box, text, confidence)...],
	box (x0, y0, x1, y1) in the image's pixels"""
	import cv2
	import numpy as np
	# imdecode, because imread doesn't like some paths
	data = np.fromfile(path, dtype=np.uint8)
	img = cv2.imdecode(data, cv2.IMREAD_COLOR)
	if img is None:
		raise ValueError(f"can't read {path}")
	# small text reads better a bit larger
	h, w = img.shape[:2]
	k = 1.0
	if max(h, w) < 2500:
		k = 1.5
		img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
	out = []
	for bb, text, conf in reader().readtext(img):
		xs = [float(p[0]) / k for p in bb]
		ys = [float(p[1]) / k for p in bb]
		out.append(((min(xs), min(ys), max(xs), max(ys)), text, float(conf)))
	return out

def readimage(path):
	"""the texts in the image at path, as [(text, confidence)...]"""
	return [(t, c) for _, t, c in readboxes(path)]

def serve(inp=sys.stdin, out=sys.stdout):
	"""the OCR process: reads image paths, one per line, and writes a JSON
	line for each one with what was read (raw: [[text, conf]...], boxes:
	[[x0, y0, x1, y1]...]), or the error"""
	for line in inp:
		path = line.rstrip("\n")
		if not path:
			continue
		try:
			got = readboxes(path)
			r = {"path": path, "raw": [[t, round(c, 3)] for _, t, c in got],
				"boxes": [[round(v, 1) for v in b] for b, _, _ in got]}
		except Exception as e:
			r = {"path": path, "error": str(e)}
		out.write(json.dumps(r, ensure_ascii=False) + "\n")
		out.flush()

if __name__ == "__main__":
	for p in sys.argv[1:]:
		print(f"== {p}")
		for t, c in readimage(p):
			print(f"{c:.2f} {t}")
