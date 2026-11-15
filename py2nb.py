"""Convert a '# %%' percent-format script into an nbformat-4 notebook (no jupytext needed)."""
import json, sys, re

def convert(src, dst, kernel="python3"):
    text = open(src, encoding="utf-8").read()
    chunks = re.split(r"^# %%(.*)$", text, flags=re.M)
    cells = []
    pre = chunks[0].strip()
    if pre:
        cells.append(("code", pre, []))
    for i in range(1, len(chunks), 2):
        marker, body = chunks[i], chunks[i + 1].strip("\n")
        tags = ["skip-export"] if "skip-export" in marker else []
        if "[markdown]" in marker:
            body = "\n".join(l[2:] if l.startswith("# ") else (l[1:] if l.startswith("#") else l) for l in body.splitlines())
            cells.append(("markdown", body, tags))
        else:
            cells.append(("code", body, tags))
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"name": kernel, "display_name": "Python 3", "language": "python"},
                       "language_info": {"name": "python"}},
          "cells": []}
    for n, (t, b, tags) in enumerate(cells):
        lines = b.splitlines(keepends=True)
        c = {"cell_type": t, "id": f"c{n:02d}", "metadata": {"tags": tags} if tags else {}, "source": lines}
        if t == "code":
            c.update(execution_count=None, outputs=[])
        nb["cells"].append(c)
    json.dump(nb, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

if __name__ == "__main__":
    convert(sys.argv[1], sys.argv[2])
