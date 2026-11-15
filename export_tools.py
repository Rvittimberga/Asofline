"""Notebook export helpers: HTML -> PDF (headless Chromium), metadata scrubbing,
page-count checks, page previews and an anonymity scan."""
from __future__ import annotations

import os
import re
import shutil
import subprocess


def html_to_pdf(html_path: str, pdf_path: str, footer_html: str | None = None, margin_mm=None) -> str:
    """Print a fixed-geometry HTML document to PDF. Prefers Playwright's Chromium;
    falls back to a locally installed Chrome/Chromium in headless mode."""
    url = "file://" + os.path.abspath(html_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(url, wait_until="networkidle")
            m = margin_mm or (0, 0, 0, 0)
            kw = dict(path=pdf_path, prefer_css_page_size=True, print_background=True,
                      margin={"top": f"{m[0]}mm", "right": f"{m[1]}mm", "bottom": f"{m[2]}mm", "left": f"{m[3]}mm"})
            if footer_html:
                kw.update(display_header_footer=True, header_template="<span></span>", footer_template=footer_html)
            pg.pdf(**kw)
            b.close()
        return pdf_path
    except ImportError:
        pass
    for exe in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        if shutil.which(exe):
            subprocess.run([exe, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={os.path.abspath(pdf_path)}", url], check=True,
                           capture_output=True)
            return pdf_path
    raise RuntimeError("No PDF exporter found: pip install playwright && playwright install chromium")


def finalize_pdf(pdf_path: str, title: str) -> int:
    """Replace document metadata with a neutral title only; return the page count."""
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(pdf_path)
    w = PdfWriter(clone_from=r)
    w._info = None  # drop existing Info dictionary (Creator/Producer/dates)
    w.add_metadata({"/Title": title, "/Author": "", "/Creator": "", "/Producer": ""})
    if "/Metadata" in w._root_object:
        del w._root_object["/Metadata"]  # remove any XMP packet
    tmp = pdf_path + ".tmp"
    with open(tmp, "wb") as f:
        w.write(f)
    os.replace(tmp, pdf_path)
    return len(PdfReader(pdf_path).pages)


def render_previews(pdf_path: str, prefix: str, dpi: int = 110) -> list[str]:
    os.makedirs(os.path.dirname(prefix), exist_ok=True)
    if shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-png", "-r", str(dpi), pdf_path, prefix], check=True)
        d = os.path.dirname(prefix)
        return sorted(os.path.join(d, f) for f in os.listdir(d) if f.startswith(os.path.basename(prefix)))
    return []


def anonymity_scan(pdf_path: str, extra_terms=()) -> dict:
    """Search visible text, links and metadata for e-mail addresses, URLs to code hosts,
    student-number-like strings and any supplied names."""
    from pypdf import PdfReader
    r = PdfReader(pdf_path)
    text = "\n".join(p.extract_text() or "" for p in r.pages)
    links = []
    for p in r.pages:
        for a in p.get("/Annots") or []:
            a = a.get_object()
            if a.get("/A") and a["/A"].get("/URI"):
                links.append(str(a["/A"]["/URI"]))
    findings = {
        "emails": re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text),
        "code_host_urls": [u for u in links if re.search(r"github|gitlab|bitbucket|drive\.google|onedrive", u)],
        "long_digit_ids": re.findall(r"\b\d{7,}\b", text),
        "group_mentions": re.findall(r"\b(group|team)\s*(no\.?|number|#)?\s*\d+\b", text, flags=re.I),
        "names_found": [t for t in extra_terms if t and t.lower() in text.lower()],
        "metadata": {k: str(v) for k, v in (r.metadata or {}).items()},
        "links": links,
    }
    findings["clean"] = not any(findings[k] for k in ("emails", "code_host_urls", "long_digit_ids", "group_mentions", "names_found"))
    return findings
