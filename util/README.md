# util: code shared by RoadBook and DayJournal

**This directory is a duplicate.** The same files are in RoadBook
(`fjballest/rb`, cloned at `~/u/trade/pylg`) and in DayJournal
(`fjballest/pyjou`, at `~/u/trade/pyjou`), and they must be kept the same,
byte for byte. The apps import them as the package `util`
(`from util.upath import showpath`, `from util import viewer`).

## Rules

1. Never change a file here in one app only. Change it in one, then copy
   the directory to the other: `util/check -s ../pyjou` (from RoadBook) or
   `util/check -s ../pylg` (from DayJournal), and commit both.
2. After changing a file, `util/check -w` writes `SUMS` again (the
   `cksum` of each file); `-s` does it too.
3. `util/check` says whether the files are those of `SUMS` and, when the
   other app's clone is next to this one, whether both are the same. The
   tests run it (`tests/test_util.py`), so a change made in one app only
   fails there.
4. Code here knows nothing of either app: what differs goes in the app,
   through the hooks these files offer (`ImageView.zoomhook`,
   `resizehook`, `enterkey`, `axesfn`, `crossfn`, `setsnap`; `windowmenu(win, main)`), never as
   an edit for one app.
5. No imports of the apps' modules, except `tvops.totrade`, which imports
   RoadBook's `data` when RoadBook calls it.

## Files

| File | What |
|------|------|
| `appconf.py` | where settings and data live: plain text files in `~/lib` |
| `upath.py` | how paths are shown (`/u/...`), compared and listed once; recent folders ignored by name |
| `applink.py` | how the two apps talk: one line per request on a local socket |
| `ocr.py` | OCR with easyocr, run in a process of its own |
| `ocrworker.py` | starts that process (the app with `--ocr`) and reads its answers |
| `viewer.py` | `ImageView`: an image with zoom and the drawing tools |
| `drawing.py` | the shapes drawn, their JSON form and undo commands |
| `drawbar.py` | the drawing toolbar and its icons |
| `phosphor.py` | the Phosphor duotone icons (MIT) `drawbar.glyph` uses |
| `look.py` | the look of the chrome: its colors, toolbars of boxed tools, keys in boxes |
| `busy.py` | the busy cursor while the app works: `with busy():`, or `Busy()` for work in the background |
| `winlayout.py` | the Window menu: tile, cascade and the windows shown |
| `keyhelp.py` | the ? popup: the keys of a window, from its actions and the image's tables |
| `helpwin.py` | Help ▸ User Guide: `doc/MANUAL.md` shown and searched |
| `tutor.py` | Help ▸ Tutorials: the lessons of `doc/TUTORIAL.md`, step by step on the real window |
| `tvops.py` | TradingView's lists of trades and orders |
| `fileopen.py` | the files macOS asks the app to open (Open With, the Dock, the Share menu) |
| `sharemenu.py` | the Share menu shortcuts that send images to the apps (as `bin/mkshare`) |
| `check` | the check described above |
