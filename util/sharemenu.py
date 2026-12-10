#
# The apps in the Share menu of macOS: a shortcut for each, shown in the
# Share Sheet, that copies the images or files shared to $TMPDIR/share-app
# (what is shared may be gone once the shortcut ends) and opens them with
# the app (open -a), as Open With does; the app takes them in through
# util/fileopen.py. As the generic script bin/mkshare does (man mkshare).
# Shortcuts must allow running scripts (Settings ▸ Advanced).
#
import os
import plistlib
import subprocess
import tempfile

SCRIPT = """d="${TMPDIR:-/tmp}/share-%(tag)s"
mkdir -p "$d"
fs=()
for f in "$@"; do
	n="$d/$(date +%%H%%M%%S)-${f:t}"
	cp "$f" "$n" && fs+=("$n")
done
[ ${#fs[@]} -gt 0 ] && open -a %(app)s "${fs[@]}"
"""

def workflow(app):
	"""the shortcut opening what is shared with app (its name, no .app)"""
	tag = "".join(c for c in app if c.isalnum()) or "app"
	inp = {"Value": {"Type": "ExtensionInput"},
		"WFSerializationType": "WFTextTokenAttachment"}
	run = {
		"WFWorkflowActionIdentifier": "is.workflow.actions.runshellscript",
		"WFWorkflowActionParameters": {
			"Shell": "/bin/zsh",
			"InputMode": "as arguments",
			"Input": inp,
			"Script": SCRIPT % {"app": "'" + app + "'", "tag": tag},
		},
	}
	return {
		"WFWorkflowClientVersion": "2302.0.4",
		"WFWorkflowMinimumClientVersion": 900,
		"WFWorkflowMinimumClientVersionString": "900",
		"WFWorkflowIcon": {
			"WFWorkflowIconStartColor": 4282601983,
			"WFWorkflowIconGlyphNumber": 59511,
		},
		"WFWorkflowTypes": ["ActionExtension"],
		"WFWorkflowInputContentItemClasses": [
			"WFImageContentItem", "WFGenericFileContentItem"],
		"WFWorkflowOutputContentItemClasses": [],
		"WFWorkflowHasShortcutInputVariables": True,
		"WFWorkflowImportQuestions": [],
		"WFQuickActionSurfaces": [],
		"WFWorkflowActions": [run],
	}

def add(app, title):
	"""sign the shortcut for app named title and open it, so Shortcuts
	asks to add it: None, or what went wrong"""
	d = tempfile.mkdtemp(prefix="share")
	raw = os.path.join(d, "raw.shortcut")
	out = os.path.join(d, title + ".shortcut")
	with open(raw, "wb") as f:
		f.write(plistlib.dumps(workflow(app), fmt=plistlib.FMT_BINARY))
	try:
		r = subprocess.run(["shortcuts", "sign", "-m", "anyone", "-i", raw, "-o", out],
			capture_output=True, text=True, timeout=60)
		if r.returncode != 0:
			return "shortcuts sign failed: " + (r.stderr.strip() or str(r.returncode))
		subprocess.run(["open", out], timeout=30)
	except (OSError, subprocess.SubprocessError) as e:
		return str(e)
	return None
