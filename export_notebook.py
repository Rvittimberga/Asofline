"""Export an executed Jupyter notebook to a print-ready A4 PDF with code hidden.

    python tools/export_notebook.py notebook/Asofline_Proposal.ipynb output/Asofline_Proposal.pdf --pages 5

What it does (the same job as `jupyter nbconvert --to webpdf --no-input`, with a fixed print stylesheet):
  * renders Markdown cells and the rich outputs of code cells (Markdown, HTML, SVG/PNG figures);
  * omits code inputs, text/stream outputs and any cell tagged `skip-export`;
  * prints with headless Chromium (export_tools.html_to_pdf), adds a page-numbered footer,
    strips identifying PDF metadata and, if --pages is given, asserts the page count.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

from export_tools import finalize_pdf, html_to_pdf, render_previews

MD = MarkdownIt("commonmark", {"html": True, "typographer": False}).enable("table")

CSS = r"""
@page { size: A4; margin: 13mm 14mm 15mm 14mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: 'Times New Roman', 'Liberation Serif', Tinos, Times, serif; color: #111; font-size: 11pt; line-height: 1.145;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; text-align: justify; hyphens: auto; }
b, strong { font-weight: 400; } em, i { font-style: normal; }
.pb { height: 0; }
h1 { font-size: 12pt; margin: 2.4mm 0 0.8mm 0; font-weight: 700; break-after: avoid; text-align: left; hyphens: manual; }\nh1.title { font-size: 19pt; line-height: 1.1; margin: 0 0 2.2mm 0; }
h2 { font-size: 12.5pt; margin: 3.2mm 0 1mm 0; font-weight: 700; break-after: avoid; text-align: left; hyphens: manual; }
p { margin: 0 0 1.2mm 0; orphans: 2; widows: 2; }
ul, ol { margin: 0.4mm 0 1.6mm 0; padding-left: 5mm; } li { margin-bottom: 0.6mm; }
blockquote { margin: 0.8mm 0 1.8mm 6mm; padding: 0; }
table { border-collapse: collapse; width: 100%; font-size: 8.8pt; line-height: 1.15; margin: 0.8mm 0 0.6mm 0; text-align: left; hyphens: manual; table-layout: fixed; }
th { text-align: left; font-weight: 400; border-top: 0.3mm solid #111; border-bottom: 0.2mm solid #111; padding: 0.8mm 2mm 0.8mm 0; vertical-align: bottom; }
td { padding: 0.4mm 2mm 0.4mm 0; vertical-align: top; }
table.num td:not(:first-child), table.num th:not(:first-child) { text-align: right; padding-right: 0; padding-left: 1mm; font-variant-numeric: tabular-nums; }
tr.tot td { border-top: 0.2mm solid #111; }
tr:last-child td { border-bottom: 0.3mm solid #111; }
.tbl, .fig { break-inside: avoid; margin: 1mm 0 1.2mm 0; }
.fig svg, .fig img { display: block; width: 100%; height: auto; }
.cap { font-size: 9pt; line-height: 1.2; margin: 0.6mm 0 0.8mm 0; text-align: left; hyphens: manual; }
.src { font-size: 8.3pt; color: #555; line-height: 1.2; margin: 0 0 1mm 0; text-align: left; }
pre { font-family: 'Times New Roman', 'Liberation Serif', Tinos, Times, serif; font-size: 9pt; line-height: 1.18; margin: 0.8mm 0 1.6mm 6mm; white-space: pre-wrap; text-align: left; hyphens: manual; }
pre code { font-family: inherit; }
.refs { font-size: 8.3pt; line-height: 1.15; text-align: left; hyphens: manual; }
.refs ol { margin: 0; padding-left: 5mm; column-count: 2; column-gap: 7mm; } .refs li { margin-bottom: 0.4mm; break-inside: avoid; }
"""

FOOTER = ("<div style='width:100%;font-family:Times New Roman,Liberation Serif,serif;font-size:9pt;color:#444;text-align:center'>"
          "<span class='pageNumber'></span></div>")


def _src(x):
    return "".join(x) if isinstance(x, list) else x


def notebook_to_html(nb: dict, title: str) -> str:
    parts = []
    for cell in nb["cells"]:
        if {"skip-export", "cover"} & set(cell.get("metadata", {}).get("tags", [])):
            continue
        if cell["cell_type"] == "markdown":
            parts.append(MD.render(_src(cell["source"])))
            continue
        if cell["cell_type"] != "code":
            continue
        for out in cell.get("outputs", []):
            if out.get("output_type") == "error":
                raise RuntimeError("notebook contains an error output; re-run it before exporting")
            if out.get("output_type") not in ("display_data", "execute_result"):
                continue                                   # streams/prints are not part of the report
            data = out.get("data", {})
            if "image/svg+xml" in data:
                svg = _src(data["image/svg+xml"])
                parts.append(f'<div class="fig">{svg[svg.find("<svg"):]}</div>')
            elif "image/png" in data:
                parts.append(f'<div class="fig"><img src="data:image/png;base64,{_src(data["image/png"]).strip()}"></div>')
            elif "text/html" in data:
                parts.append(f'<div class="fig">{_src(data["text/html"])}</div>')
            elif "text/markdown" in data:
                parts.append(MD.render(_src(data["text/markdown"])))
    soup = BeautifulSoup("<div id='doc'>" + "\n".join(parts) + "</div>", "html.parser")
    # captions ("Figure n:" / "Table n:") and source lines get report styling
    for p in soup.find_all("p"):
        txt = p.get_text(" ", strip=True)
        if p.get("class"):
            continue
        if re.match(r"^(Figure|Table) \d+[.:]", txt):
            p["class"] = ["cap"]
        elif txt.startswith("Source:"):
            p["class"] = ["src"]
    # keep table caption + table + source together
    for tbl in soup.find_all("table"):
        prev, nxt = tbl.find_previous_sibling(), tbl.find_next_sibling()
        wrap = soup.new_tag("div", attrs={"class": "tbl"})
        tbl.insert_before(wrap)
        if prev is not None and "cap" in (prev.get("class") or []):
            wrap.append(prev.extract())
        wrap.append(tbl.extract())
        if nxt is not None and "src" in (nxt.get("class") or []):
            wrap.append(nxt.extract())
    # attach figure captions/sources to the figure they describe
    for fig in soup.find_all("div", class_="fig"):
        for _ in range(2):
            nxt = fig.find_next_sibling()
            if nxt is not None and nxt.name == "p" and set(nxt.get("class") or []) & {"cap", "src"}:
                fig.append(nxt.extract())
    for h in soup.find_all("h1"):
        prev = h.find_previous_sibling()
        if prev is None or "pb" in (prev.get("class") or []):
            h["class"] = ["title"]
    for a in soup.find_all("a"):
        a["href"] = a.get("href", "")
    body = str(soup)
    return (f'<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>{title}</title>'
            f"<style>{CSS}</style></head><body>{body}</body></html>")


def cover_html(nb: dict, title: str) -> str | None:
    """Rich outputs of cells tagged `cover`, as a full-bleed page without margins or footer."""
    parts = []
    for cell in nb["cells"]:
        if "cover" in cell.get("metadata", {}).get("tags", []):
            for out in cell.get("outputs", []):
                data = out.get("data", {})
                if "text/html" in data:
                    parts.append(_src(data["text/html"]))
    if not parts:
        return None
    return (f'<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>{title}</title>'
            "<style>@page { size: A4; margin: 0; } html, body { margin: 0; padding: 0; } "
            "* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }</style></head>"
            f"<body>{''.join(parts)}</body></html>")


def export(ipynb: str, pdf: str, pages: int | None = None, title: str = "Asofline: Business Proposal",
           footer_label: str = ""):
    """Report pages (numbered) are printed first and checked against `pages`; a cover page, if the notebook has
    one, is printed separately without footer and merged in front. The five-page version is also kept."""
    from pypdf import PdfReader, PdfWriter
    nb = json.load(open(ipynb, encoding="utf-8"))
    out_dir = os.path.dirname(os.path.abspath(pdf)); os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(pdf))[0]
    build = os.path.join(out_dir, "build"); os.makedirs(build, exist_ok=True)
    body_html = os.path.join(build, stem + "_report.html")
    open(body_html, "w", encoding="utf-8").write(notebook_to_html(nb, title))
    body_pdf = os.path.join(out_dir, stem + "_no_cover.pdf")
    html_to_pdf(body_html, body_pdf, footer_html=FOOTER.format(label=footer_label), margin_mm=(13, 14, 15, 14))
    n = finalize_pdf(body_pdf, title=title)
    if pages is not None:
        assert n == pages, f"expected exactly {pages} report pages, got {n}"
    ch = cover_html(nb, title)
    if ch:
        cover_file = os.path.join(build, stem + "_cover.html")
        open(cover_file, "w", encoding="utf-8").write(ch)
        cover_pdf = os.path.join(build, stem + "_cover.pdf")
        html_to_pdf(cover_file, cover_pdf)
        assert len(PdfReader(cover_pdf).pages) == 1, "cover must be exactly one page"
        w = PdfWriter()
        for f in (cover_pdf, body_pdf):
            for pg in PdfReader(f).pages:
                w.add_page(pg)
        with open(pdf, "wb") as fh:
            w.write(fh)
    else:
        shutil.copy(body_pdf, pdf)
    total = finalize_pdf(pdf, title=title)
    prev = os.path.join(out_dir, "preview")
    shutil.rmtree(prev, ignore_errors=True)
    previews = render_previews(pdf, os.path.join(prev, stem.lower()))
    print(f"{pdf}: {total} pages ({n} report pages + {total - n} cover); previews: {len(previews)}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ipynb"); ap.add_argument("pdf"); ap.add_argument("--pages", type=int)
    a = ap.parse_args()
    export(a.ipynb, a.pdf, a.pages)
