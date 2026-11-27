from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import get_settings
from app.errors import AppError
from app.services.document_text import pdf_structure
from app.services.knowledge_ai import cite_quote


def test_pdf_evidence_identifies_page_and_extracted_line(monkeypatch):
    monkeypatch.setattr(get_settings(), "pdf_layout", False)
    writer = PdfWriter()
    for text in ("First page", "Second page"):
        page = writer.add_blank_page(300, 300)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            }
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 250 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = stream
    output = BytesIO()
    writer.write(output)
    content, locations = pdf_structure(output.getvalue())
    assert content == "First page\nSecond page"
    source = {"content": content, "locator": {"pdf_lines": locations}}
    assert cite_quote(source, "Second page")["locator"]["pdf_location"] == {
        "page": 2,
        "page_line": 1,
        "block_type": "native_text",
    }


def test_pdf_without_text_reports_ocr_required(monkeypatch):
    monkeypatch.setattr("app.services.document_text.shutil.which", lambda _: None)
    writer = PdfWriter()
    writer.add_blank_page(300, 300)
    output = BytesIO()
    writer.write(output)
    with pytest.raises(AppError) as exc:
        pdf_structure(output.getvalue())
    assert exc.value.code == "OCR_REQUIRED"


def test_scanned_page_preserves_ocr_rectangle(monkeypatch):
    monkeypatch.setattr(
        "app.services.document_text.ocr_pdf_page",
        lambda *_: [
            ("Scanned text", {"block_type": "ocr_text", "bbox": [12, 20, 90, 40]}),
        ],
    )
    writer = PdfWriter()
    writer.add_blank_page(300, 300)
    output = BytesIO()
    writer.write(output)
    text, locations = pdf_structure(output.getvalue())
    assert text == "Scanned text"
    assert locations == [
        {"page": 1, "page_line": 1, "block_type": "ocr_text", "bbox": [12, 20, 90, 40]}
    ]


def test_layout_ocr_runs_when_scan_has_only_a_native_footer(monkeypatch):
    from PIL import Image
    from pypdf import PdfReader

    monkeypatch.setattr(get_settings(), "pdf_layout", True)
    raster = BytesIO()
    Image.new("RGB", (300, 300), "white").save(raster, format="PDF")
    writer = PdfWriter()
    page = writer.add_page(PdfReader(raster).pages[0])
    overlay = PdfWriter()
    footer = overlay.add_blank_page(300, 300)
    footer[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): overlay._add_object(
                        DictionaryObject(
                            {
                                NameObject("/Type"): NameObject("/Font"),
                                NameObject("/Subtype"): NameObject("/Type1"),
                                NameObject("/BaseFont"): NameObject("/Helvetica"),
                            }
                        )
                    ),
                }
            ),
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 20 Td (Page 1) Tj ET")
    footer[NameObject("/Contents")] = overlay._add_object(stream)
    page.merge_page(footer)
    output = BytesIO()
    writer.write(output)

    monkeypatch.setattr(
        "app.services.document_text.ocr_pdf_page",
        lambda *_: [
            ("Recovered scan content", {"block_type": "ocr_text"}),
        ],
    )
    text, locations = pdf_structure(output.getvalue())
    assert text == "Recovered scan content"
    assert locations == [{"block_type": "ocr_text", "page": 1, "page_line": 1}]
