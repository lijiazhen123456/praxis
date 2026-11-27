"""PDF table cells and text lines in PDF point coordinates."""

from io import BytesIO
from pathlib import Path

import pdfplumber

from app.services.common import fail


def extract(content, ocr):
    lines, locations = [], []
    with pdfplumber.open(content if isinstance(content, Path) else BytesIO(content)) as document:
        for number, page in enumerate(document.pages, 1):
            page_rows = []
            tables = page.find_tables()
            for table_index, table in enumerate(tables):
                values = table.extract()
                headers = values[0] if values else []
                for row_index, row in enumerate(table.rows):
                    for column, bbox in enumerate(row.cells):
                        if bbox is None:
                            continue
                        value = values[row_index][column]
                        if value:
                            page_rows.append(
                                (
                                    bbox[1],
                                    bbox[0],
                                    value.replace("\n", " "),
                                    {
                                        "block_type": "table_cell",
                                        "bbox": list(bbox),
                                        "table": table_index,
                                        "row": row_index,
                                        "column": column,
                                        "table_headers": headers,
                                    },
                                )
                            )
            for line in page.extract_text_lines():
                bbox = [line["x0"], line["top"], line["x1"], line["bottom"]]
                if any(
                    t.bbox[0] <= bbox[0]
                    and bbox[2] <= t.bbox[2]
                    and t.bbox[1] <= bbox[1]
                    and bbox[3] <= t.bbox[3]
                    for t in tables
                ):
                    continue
                page_rows.append(
                    (bbox[1], bbox[0], line["text"], {"block_type": "native_text", "bbox": bbox})
                )
            text_length = sum(len(value.strip()) for _, _, value, _ in page_rows)
            scanned_image = any(
                max(0, min(page.width, image["x1"]) - max(0, image["x0"]))
                * max(0, min(page.height, image["bottom"]) - max(0, image["top"]))
                >= 0.6 * page.width * page.height
                for image in page.images
            )
            needs_ocr = not page_rows or (scanned_image and text_length < 40)
            recognized = ocr(content, number) if needs_ocr else []
            if recognized:
                for index, (value, location) in enumerate(recognized, 1):
                    lines.append(value)
                    locations.append({**location, "page": number, "page_line": index})
            elif page_rows:
                for index, (_, _, value, location) in enumerate(
                    sorted(page_rows, key=lambda item: (item[0], item[1])), 1
                ):
                    lines.append(value)
                    locations.append(
                        {**location, "page": number, "page_line": index, "bbox_unit": "pdf_point"}
                    )
            if sum(len(line.encode()) for line in lines) > 10 * 1024 * 1024:
                fail("DOCUMENT_TOO_LARGE", "PDF 提取正文超过10MB")
            page.close()
    if not lines:
        fail("OCR_REQUIRED", "PDF 未识别到文字，请检查扫描清晰度或上传文字版")
    return "\n".join(lines), locations
