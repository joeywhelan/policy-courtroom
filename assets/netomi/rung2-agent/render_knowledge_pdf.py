"""Render knowledge.md to knowledge.pdf (the knowledge source is uploaded as a PDF).

Each article starts a new page. Run from the repo root after changing knowledge.md:

    uv run --with markdown python assets/netomi/rung2-agent/render_knowledge_pdf.py
"""

import subprocess
import tempfile
from pathlib import Path

import markdown

HERE = Path(__file__).parent
STYLE = """
body { font-family: Arial, sans-serif; font-size: 12pt; line-height: 1.5; margin: 0.8in; }
h2 { break-before: page; }
h1 + h2 { break-before: auto; }
"""

# Each line becomes its own paragraph.
html = markdown.markdown((HERE / "knowledge.md").read_text().replace("\n", "\n\n"))
page = f"<!doctype html><html><head><meta charset='utf-8'><style>{STYLE}</style></head>" \
       f"<body>{html}</body></html>"
with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
    f.write(page)
subprocess.run(["google-chrome", "--headless", "--no-pdf-header-footer",
                f"--print-to-pdf={HERE / 'knowledge.pdf'}", f.name], check=True,
               capture_output=True)
print(f"Wrote {HERE / 'knowledge.pdf'}")
