# bin: project scripts

Copies of the generic scripts in `~/bin` that this project uses, so it
builds, installs and releases by itself. The copies in `~/bin` are the
canonical ones (manual pages in `~/man`: `man mkprj`, `man md2pdf`);
refresh these with `cp ~/bin/mkprj ~/bin/releaseprj ~/bin/syncprj
~/bin/md2pdf ~/bin/mkshare bin/`.
They are the same in RoadBook (rb, `~/u/trade/pylg`)
and DayJournal (dj, `~/u/trade/pyjou`).

Each acts on the project given as `dir`, else the git repo holding the
script (this one, from `bin/`), else the git repo of the current
directory. What to build and release comes from the project: its one
`*.spec` (the program name is the spec's, `dj.spec`: dj; the app is its
BUNDLE name), the workflow in `.github/workflows` run by hand
(workflow_dispatch, input "version"), and the default branch. A file
`.prj` at the top of the project may set, in sh, any of:

	spec=x.spec app=X.app build='cmd leaving dist/X.app' prog= workflow=
	branch= assets=N (downloads in a release, 3)
	versionfile= (version.py, "-" none)

## mkprj [-b] [dir]

Build the app and install it in /Applications in place of the old one
(quitting it if running), and make its Dock icons open that one.
`-b` only builds it (in `dist/`).

## releaseprj [-n] [-i] [-s vOLD] vX.Y[.Z] notes.md [dir]

Make a GitHub release from the default branch, clean and up to date:
write the version to `version.py`, commit and push it, run the release
workflow, wait for it, check its downloads, and set the release notes
from `notes.md` (adding a paragraph on what each download holds).

- `-n` dry run: only check, and say what it would do
- `-i` then install it here with mkprj
- `-s vOLD` the release fixes vOLD, which loses its downloads

Fixes bump the third number, new features the second.

## syncprj [-I] [-r vX.Y[.Z] notes.md [-s vOLD] [-n]] [dir]

Pull (rebasing local commits on top, keeping uncommitted changes), push
what GitHub does not have, then build and install with mkprj.

- `-I` do not build and install
- `-r` make that release with releaseprj and install it (no second
  build); `-s` and `-n` go to releaseprj (with `-n` the sync is still done)

## md2pdf [file.md | dir]...   or   md2pdf file.md file.pdf

Make PDFs from Markdown: `file.md` gives `file.pdf` next to it, a dir a
PDF for each `*.md` in it; no arguments, the `.md` files of `./doc`. Each
PDF has a table of contents after the title (`##` and `###`, with page
numbers), page numbers at the foot, and the headings as its outline
(bookmarks). Links to `x.md` go to `x.pdf`. It needs markdown-it-py,
mdit-py-plugins and WeasyPrint (installed once with pip install --user)
and the Pango library.

## mkshare [-n] app [title]

Put the app in the macOS Share menu (also the one of a screenshot's
thumbnail): a shortcut named `title` (the app's name by default), shown in
the Share Sheet, that copies the images or files shared to
`$TMPDIR/share-app` and opens them with the app (`open -a`), as Open With
does. It is signed with `shortcuts sign` and opened, so Shortcuts asks to
add it; Shortcuts must allow running scripts (Settings ▸ Advanced). `-n`
only writes `title.shortcut`, unsigned. The app must accept the files
(CFBundleDocumentTypes in its spec, and the open events: util/fileopen.py).
Made once per Mac: `bin/mkshare rb3 RoadBook`, `bin/mkshare dayjournal3
DayJournal`.

## Examples

	bin/syncprj				# up to date with GitHub, installed
	bin/releaseprj -n v3.36 notes.md	# can it be released?
	bin/syncprj -r v3.36 notes.md		# sync, release, install the release
	bin/md2pdf				# PDFs of every doc/*.md

A file `guide` at the top of the project is for personal notes and quick
reminders: git ignores it.
