"""발행물의 인쇄 크기, 글꼴, 벡터 경로와 해상도를 검사한다."""
from pathlib import Path
from xml.etree import ElementTree

import pymupdf
import pytest
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_publication_formats(lang):
    stem = ROOT / f"system-architecture-{lang}"
    pdf = stem.with_suffix(".pdf")
    pages = PdfReader(pdf).pages
    assert len(pages) == 1
    page = pages[0]
    assert float(page.mediabox.width) * 25.4 / 72 == pytest.approx(175, abs=.01)
    for ref in page["/Resources"]["/Font"].values():
        font = ref.get_object()
        assert font["/FontDescriptor"]["/FontFile2"].get_data()
        assert "/ToUnicode" in font
    text = page.extract_text()
    for term in ("A1", "PZEM-004T", "10.42.0.0/24", "HMAC", "det/est", "det/alarm",
                 "status", "LWT", "SQLite", "chrony", "Grafana", "CUSUM", "buckets",
                 "계층 2" if lang == "ko" else "Layer 2",
                 "증발기 배관 온도 Te" if lang == "ko" else "evaporator pipe temperature Te",
                 "gt 버킷 생성" if lang == "ko" else "buckets: creates gt bucket"):
        assert term in text
    with pymupdf.open(pdf) as doc:
        assert not doc[0].get_images()
        spans = [span for block in doc[0].get_text("dict")["blocks"]
                 for line in block["lines"] for span in line["spans"]]
        assert min(s["size"] for s in spans) >= 8
        assert all(doc[0].rect.contains(pymupdf.Rect(s["bbox"])) for s in spans)
    svg = ElementTree.parse(stem.with_suffix(".svg")).getroot()
    assert svg.get("width") == "175mm"
    assert min(s["size"] for s in spans) * 175 / float(svg.get("viewBox").split()[2]) >= 2.82
    assert not svg.findall(".//{*}text")
    assert svg.findall(".//{*}path") and not svg.findall(".//{*}image")
    with Image.open(stem.with_suffix(".png")) as png:
        assert png.info["dpi"] == pytest.approx((300, 300), abs=.01)
        assert png.width == pytest.approx(175 * 300 / 25.4, abs=1)
        assert png.height == pytest.approx(float(page.mediabox.height) * 300 / 72, abs=1)
        with Image.open(ROOT / f"{stem.name}-gray.png") as gray:
            assert gray.mode == "L"
            assert gray.size == png.size
            assert gray.info["dpi"] == png.info["dpi"]
