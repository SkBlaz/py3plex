"""Fail on clipped PDF text, incomplete evidence, or overfull LaTeX boxes."""

import argparse
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


def check_pdf(pdf: Path) -> None:
    """Inspect every page's text geometry and the corresponding build log."""
    log = pdf.with_suffix(".log").read_text(encoding="utf-8", errors="replace")
    overfull = [
        float(value)
        for value in re.findall(
            r"Overfull \\[hv]box \(([\d.]+)pt too (?:wide|high)\)", log
        )
    ]
    if any(value > 0.5 for value in overfull):
        raise ValueError(f"Overfull boxes exceed 0.5pt: {overfull}")
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    compact = " ".join(text.split())
    for required in (
        "def commuter_network(",
        "return values, elapsed, peak",
        "Result equivalence (items and attributes): PASS",
        "3873",
        "3881",
    ):
        if required not in compact:
            raise ValueError(f"Missing or uncopyable PDF content: {required}")
    for artifact in ("\ufffe", "\u2423", "\u02d3\u2192"):
        if artifact in text:
            raise ValueError(f"PDF text-layer artifact: {artifact!r}")
    bbox = subprocess.check_output(
        ["pdftotext", "-bbox-layout", str(pdf), "-"], text=True
    )
    document = ET.fromstring(bbox)
    ns = {"x": "http://www.w3.org/1999/xhtml"}
    pages = document.findall(".//x:page", ns)
    sparse = []
    for i, page in enumerate(pages, 1):
        width, height = float(page.attrib["width"]), float(page.attrib["height"])
        body_words = 0
        for word in page.findall(".//x:word", ns):
            xmin, xmax = float(word.attrib["xMin"]), float(word.attrib["xMax"])
            ymin, ymax = float(word.attrib["yMin"]), float(word.attrib["yMax"])
            if xmin < 0 or xmax > width or ymin < 0 or ymax > height:
                raise ValueError(f"Clipped text on viewer page {i}: {word.text}")
            body_words += 80 < ymin < height - 80
        if body_words < 35:
            sparse.append((i, body_words))
    print(f"Verified {len(pages)} pages: no clipped text or overfull boxes.")
    print(f"Pages with fewer than 35 body words (inspect front/back matter): {sparse}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    check_pdf(parser.parse_args().pdf)


if __name__ == "__main__":
    main()
