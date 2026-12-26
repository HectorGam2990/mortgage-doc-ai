"""Write the public demo: the same screen, with the fictional files processed in advance.

It has no server and no upload, so nobody can send it a real person's documents.
"""

import json
import re
import shutil
from pathlib import Path

from .engines import RulesEngine
from .pipeline import build_workbook, process_case
from .reader import render_page
from .samples import build_cases

STATIC = Path(__file__).parent / "static"
REPO = "https://github.com/HectorGam2990/mortgage-doc-ai"
NOTE = f"""<p id="demo-note"><strong>Demo.</strong> Every person and document here is fictional.
      These results were saved in advance with the offline rules engine. To upload PDFs or use the
      AI engine, run <a href="{REPO}">the full app from GitHub</a>.</p>"""


def write_demo(out: Path) -> None:
    shutil.rmtree(out / "cases", ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("app.js", "style.css"):
        shutil.copy(STATIC / name, out / name)
    html = (STATIC / "index.html").read_text()
    html = html.replace('<html lang="en">', '<html lang="en" data-demo>')
    html = html.replace("/static/", "")
    html = re.sub(r'<label id="drop".*?</label>', lambda _: NOTE, html, flags=re.S)
    (out / "index.html").write_text(html)

    for name, files in build_cases().items():
        folder = out / "cases" / name
        folder.mkdir(parents=True)
        case = process_case(files, RulesEngine())
        body = {"id": name, "report": case.report.model_dump(mode="json")}
        (folder / "case.json").write_text(json.dumps(body, ensure_ascii=False))
        build_workbook(case.report).save(folder / "report.xlsx")
        for index, (data, pages) in enumerate(zip(case.files, case.pages, strict=True)):
            for number, page in enumerate(pages, 1):
                (folder / f"{index}-{number}.png").write_bytes(render_page(data, page, number))
