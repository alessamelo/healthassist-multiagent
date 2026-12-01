"""
Download the MedlinePlus pages used as the knowledge base (RAG, R12).

Only public pages about the two systems in scope (renal and hepatic) are used.
Each page is saved as a small Markdown file in documents/ with a header that
keeps its title, URL and system, so every answer can cite its source.

Run once from the repository root (needs internet):
    python 06_Knowledge_Base/download_medlineplus.py
"""

from __future__ import annotations

import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent / "documents"

# (system, url). Lab-test pages explain each value; health topics explain the conditions.
PAGES = [
    # --- renal ---
    ("renal", "https://medlineplus.gov/lab-tests/creatinine-test/"),
    ("renal", "https://medlineplus.gov/lab-tests/bun-blood-urea-nitrogen/"),
    ("renal", "https://medlineplus.gov/lab-tests/glomerular-filtration-rate-gfr-test/"),
    ("renal", "https://medlineplus.gov/lab-tests/potassium-blood-test/"),
    ("renal", "https://medlineplus.gov/lab-tests/sodium-blood-test/"),
    ("renal", "https://medlineplus.gov/chronickidneydisease.html"),
    ("renal", "https://medlineplus.gov/kidneyfailure.html"),
    ("renal", "https://medlineplus.gov/kidneydiseases.html"),
    ("renal", "https://medlineplus.gov/ency/article/000501.htm"),   # acute kidney failure
    ("renal", "https://medlineplus.gov/ency/article/001179.htm"),   # high potassium level
    # --- hepatic ---
    ("hepatic", "https://medlineplus.gov/lab-tests/liver-function-tests/"),
    ("hepatic", "https://medlineplus.gov/lab-tests/alt-blood-test/"),
    ("hepatic", "https://medlineplus.gov/lab-tests/ast-test/"),
    ("hepatic", "https://medlineplus.gov/lab-tests/alkaline-phosphatase/"),
    ("hepatic", "https://medlineplus.gov/lab-tests/bilirubin-blood-test/"),
    ("hepatic", "https://medlineplus.gov/lab-tests/albumin-blood-test/"),
    ("hepatic", "https://medlineplus.gov/liverdiseases.html"),
    ("hepatic", "https://medlineplus.gov/hepatitis.html"),
    ("hepatic", "https://medlineplus.gov/cirrhosis.html"),
    ("hepatic", "https://medlineplus.gov/jaundice.html"),
    ("hepatic", "https://medlineplus.gov/ency/article/000245.htm"),  # autoimmune hepatitis
]


class _TextExtractor(HTMLParser):
    """Keeps the visible text of the page body.

    Lab-test and encyclopedia pages: everything inside <article>.
    Health-topic pages: only the summary box (<div id="topic-summary">),
    because the rest of those pages is a list of links.
    """

    SKIP = {"script", "style", "nav", "header", "footer", "noscript", "button", "form"}
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "tr", "div", "section"}

    def __init__(self, container_id: str | None = None):
        super().__init__()
        self.container_id = container_id
        self._div_depth = 0       # used to find the end of the container div
        self.title = ""
        self.parts: list[str] = []
        self._in_title = False
        self._skip = 0
        self._inside = 0          # depth inside <article>/<main>

    def handle_starttag(self, tag, attrs):
        if self.container_id:
            # Count <div> depth only once we are inside the container.
            if tag == "div" and self._inside:
                self._div_depth += 1
            if dict(attrs).get("id") == self.container_id:
                self._inside, self._div_depth = 1, 1
        elif tag in ("article", "main"):
            self._inside += 1
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.parts.append("## ")

    def handle_endtag(self, tag):
        if self.container_id:
            if tag == "div" and self._inside:
                self._div_depth -= 1
                if self._div_depth == 0:
                    self._inside = 0
        elif tag in ("article", "main"):
            self._inside -= 1
        if tag in self.SKIP:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._inside > 0 and self._skip == 0:
            self.parts.append(data)


def page_to_markdown(html: str) -> tuple[str, str]:
    container = "topic-summary" if 'id="topic-summary"' in html else None
    parser = _TextExtractor(container)
    parser.feed(html)
    title = parser.title.split(":")[0].split("|")[0].strip()
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r"^##\s*$", "", text, flags=re.MULTILINE)   # drop empty headings
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    # Lab-test pages end with references and link lists: cut them off.
    text = re.split(r"\n## (?:References|Related Health Topics|Related Medical Tests)",
                    text)[0].strip()
    return title, text


def download(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "HealthAssist-course-project"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    for system, url in PAGES:
        slug = re.sub(r"[^a-z0-9]+", "-", url.split("medlineplus.gov/")[1].lower()).strip("-")
        try:
            title, text = page_to_markdown(download(url))
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"FAILED  {url}: {exc}")
            continue
        header = f"---\ntitle: {title}\nurl: {url}\nsystem: {system}\n---\n\n"
        (DOCS_DIR / f"{system}-{slug}.md").write_text(header + text + "\n", encoding="utf-8")
        print(f"OK      {system:8} {len(text):6} chars  {title}")


if __name__ == "__main__":
    main()
