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

	spec=x.spec app='X.app [Y.app]' build='cmd leaving dist/X.app' prog= workflow=
	branch= assets=N (downloads in a release, 3)
	versionfile= (version.py, "-" none)

## mkprj [-b] [dir]

Build the app and install it in /Applications in place of the old one
(quitting it if running), and make its Dock icons open that one; its
tiles among the recent apps of the Dock go (they looked like a second copy
running). A spec with more than one BUNDLE installs them all (DayJournal's
builds TradeBar, the app in its menu bar, too); one in the menu bar only
(LSUIElement) that was running is started again.
`-b` only builds it (in `dist/`).

## releaseprj [-n] [-i] [version] [notes.md] [dir]

Make a GitHub release from the default branch, clean and up to date:
write the version to `version.py` and the release's header line on top
of `RELNOTES`, commit and push them, run the release workflow, wait for
it, check its downloads, and set the release notes (adding a paragraph on
what each download holds). The notes are `notes.md` when given, else
those of `RELNOTES` since the last release. Then the older releases
lose their downloads (their notes and tags stay), and the build
artifacts of the workflow go but for this release's, so they do not
fill the repo's Actions storage. A build that GitHub finds no
machine for (it ends cancelled, often the macOS one) is run again, up to
4 times.

A version already pushed (its commit `release vX.Y` is on the branch)
whose release did not come out is not made again: `releaseprj v4.11`,
with no new commit, version or header, waits for its run of the
workflow, or runs again the jobs that failed (a new run when GitHub will
not), and sees the release through to published, with its notes. When it
is out already, it says so and does nothing.

- `-n` dry run: only check, and say what it would do
- `-i` then install it here with mkprj

Fixes bump the third number, new features the second. The version is
`v4.2` or `v4.1.1` as given, else the next one after the last release
(the newest tag): `vX.X`, the default, the next minor (`v4.1` after
`v4.0.2`), `vX.X.X` the next fix (`v4.0.3`), `vX` the next major (`v5.0`);
the X is a literal X.

`RELNOTES`, at the top of the project, gets a note with each change, most
recent first, indented by a tab (markdown without it). A header line
`vX.Y yyyy-mm-dd` above each release's notes is written by releaseprj; the
notes above the first one are those since the last release:

	<tab>- The newest change.
	<tab>- An older one.
	v4.0 2026-12-10
	<tab>- A change in 4.0.

## syncprj [-I] [-r [version] [notes.md] [-n]] [dir]

Pull (rebasing local commits on top, keeping uncommitted changes), push
what GitHub does not have, then build and install with mkprj.

- `-I` do not build and install
- `-r` make a release with releaseprj (the next minor one, or as
  `version` says) and install it (no second build); `-n` goes
  to releaseprj (with `-n` the sync is still done)

## md2pdf [file.md | dir]...   or   md2pdf file.md file.pdf

Make PDFs from Markdown: `file.md` gives `file.pdf` next to it, a dir a
PDF for each `*.md` in it; no arguments, the `.md` files of `./doc`. Each
PDF has a table of contents after the title (`##` and `###`, with page
numbers), page numbers at the foot, and the headings as its outline
(bookmarks). Links to `x.md` beside it go to `x.pdf`. A code span
naming a file of the project or a Python def, class or global in it
links to it as an acme address relative to the PDF
(`../journal.py:/^def.parse[(]/`, `.` for a space), so B3 on it in
apdf opens the source
there; all relative links stay relative. It needs markdown-it-py,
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
	bin/releaseprj -n			# can the next minor be released? (notes)
	bin/releaseprj vX.X.X			# release the next fix
	bin/syncprj -r				# sync, release the next minor, install it
	bin/md2pdf				# PDFs of every doc/*.md

A file `guide` at the top of the project is for personal notes and quick
reminders: git ignores it.
