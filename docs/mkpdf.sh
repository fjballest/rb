#!/bin/sh
# make the PDFs of the documents in this directory: pandoc to HTML, then
# WeasyPrint prints it, with a table of contents after the title and the
# headings as the PDF's outline (bookmarks). Usage: sh docs/mkpdf.sh
cd "$(dirname "$0")" || exit 1
command -v weasyprint >/dev/null 2>&1 || { echo "no weasyprint found: pip install weasyprint" >&2; exit 1; }
for md in *.md; do
	base=${md%.md}
	title=$(head -1 "$md" | sed 's/^# *//')
	# the first heading is the title; a table of contents of the sections
	# and their parts follows it, on a page of its own
	pandoc -f gfm "$md" -s --shift-heading-level-by=-1 --toc --toc-depth=2 \
		--metadata title="$title" --metadata toc-title=Contents -c pdf.css --resource-path=. |
		sed 's/href="\([A-Za-z]*\)\.md/href="\1.pdf/g' >"$base.html" &&
	weasyprint -q "$base.html" "$base.pdf" &&
	echo "$base.pdf"
	rm -f "$base.html"
done
