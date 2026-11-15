"""Minimal notebook executor used ONLY because Jupyter/IPython were not installed in the build
environment. Runs code cells top-to-bottom in one fresh namespace (a clean kernel) and stores
standard nbformat outputs: stdout/stderr streams, display() of Markdown/HTML/DataFrames, and
matplotlib figures (image/svg+xml + image/png, like the inline backend). With Jupyter, use:
    jupyter nbconvert --to notebook --execute --inplace <notebook>.ipynb
"""
import base64, contextlib, io, json, os, sys, traceback, types

CURRENT = []


def _install_shims():
    try:
        import IPython.display  # noqa: F401  (real IPython available: nothing to do)
        return
    except ImportError:
        pass

    class _Rich:
        def __init__(self, data): self.data = data
    class Markdown(_Rich): mime = "text/markdown"
    class HTML(_Rich): mime = "text/html"

    def display(*objs):
        for o in objs:
            if isinstance(o, _Rich):
                CURRENT.append({"output_type": "display_data", "metadata": {},
                                "data": {o.mime: o.data, "text/plain": f"<{type(o).__name__} object>"}})
            elif hasattr(o, "to_html"):
                CURRENT.append({"output_type": "display_data", "metadata": {},
                                "data": {"text/html": o.to_html(), "text/plain": o.to_string()}})
            elif o is not None:
                CURRENT.append({"output_type": "display_data", "metadata": {}, "data": {"text/plain": repr(o)}})

    ip = types.ModuleType("IPython"); disp = types.ModuleType("IPython.display")
    disp.display, disp.Markdown, disp.HTML = display, Markdown, HTML
    ip.display = disp
    ip.get_ipython = lambda: None
    ip.version_info = (0, 0, 0)
    sys.modules["IPython"], sys.modules["IPython.display"] = ip, disp


def _flush_figures():
    import matplotlib.pyplot as plt
    for num in plt.get_fignums():
        fig = plt.figure(num)
        svg, png = io.StringIO(), io.BytesIO()
        fig.savefig(svg, format="svg", transparent=True)
        fig.savefig(png, format="png", dpi=150, facecolor="white")
        s = svg.getvalue()
        CURRENT.append({"output_type": "display_data", "metadata": {},
                        "data": {"image/svg+xml": s[s.index("<svg"):],
                                 "image/png": base64.b64encode(png.getvalue()).decode(),
                                 "text/plain": f"<Figure {num}>"}})
    plt.close("all")


def run(path):
    nb = json.load(open(path, encoding="utf-8"))
    os.chdir(os.path.dirname(os.path.abspath(path)))
    sys.path.insert(0, os.getcwd())
    _install_shims()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.show = lambda *a, **k: _flush_figures()
    ns = {"__name__": "__main__"}
    count = 0
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        count += 1
        CURRENT.clear()
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                exec(compile("".join(cell["source"]), f"<cell {count}>", "exec"), ns)
                _flush_figures()
        except Exception as e:
            CURRENT.append({"output_type": "error", "ename": type(e).__name__, "evalue": str(e),
                            "traceback": traceback.format_exc().splitlines()})
            cell["outputs"], cell["execution_count"] = list(CURRENT), count
            json.dump(nb, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            print(out.getvalue()); raise
        streams = [{"output_type": "stream", "name": n, "text": b.getvalue().splitlines(keepends=True)}
                   for n, b in (("stdout", out), ("stderr", err)) if b.getvalue()]
        cell["outputs"], cell["execution_count"] = streams + list(CURRENT), count
    json.dump(nb, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"executed {count} code cells: {path}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        run(p)
