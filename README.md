# Asofline business proposal

- `notebook/Asofline_Proposal.ipynb`: the report (text, code and figures). Code cells compute the simulated example and the forecast.
- `output/Asofline_Proposal.pdf`: cover page + 5 numbered report pages (6 pages in total).
- `output/Asofline_Proposal_no_cover.pdf`: the 5 report pages only.
- `tools/`: exporter (Jupyter notebook to PDF through headless Chromium) and helper scripts.

Run from this folder:
    pip install -r requirements.txt && playwright install chromium
    python tools/run_notebook.py "$PWD/notebook/Asofline_Proposal.ipynb"      # or run all cells in Jupyter
    python tools/export_notebook.py notebook/Asofline_Proposal.ipynb output/Asofline_Proposal.pdf --pages 5

The cover is the first code cell (tag `cover`). All market data in the example is simulated and all business figures are assumptions.
Font: Times New Roman if installed, otherwise Liberation Serif.
