"""Extract searchable text while retaining the original uploaded bytes."""

import csv
import os
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from app.services.common import fail

FORMATS = {".txt", ".md", ".doc", ".docx", ".pdf"}
MAX_EXTRACTED_BYTES = 10 * 1024 * 1024
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

BOOK_CHAPTER = re.compile(r"(?i)^(?:第\s*[\d一二三四五六七八九十百零〇]+\s*[章节篇]|chapter\s+\d+)")
BOOK_SECTION = re.compile(r"^\d{1,2}(?:\.\d{1,2}){1,3}(?:[ \t]+[A-Za-z]|[ \t]*[\u3400-\u9fff])")


def book_structure(lines):
    headings, context = [], {}
    chapter = section = ""
    for index, line in enumerate(lines):
        title = re.sub(r"^#{1,6}\s+", "", line.strip())
        if len(title) > 100 or re.search(r"[。！？；]", title):
            continue
        if BOOK_CHAPTER.match(title):
            chapter = re.sub(r"[\s…·.]+\d+$", "", title).strip()
            section = ""
        elif BOOK_SECTION.match(title):
            section = re.sub(r"[\s…·.]+\d+$", "", title).strip()
        else:
            continue
        headings.append(index)
        context[index] = {"study_chapter": chapter, "study_section": section}
    return headings, context


def filename_for_upload(value):
    # Browser names may contain Windows separators. Persist only the basename.
    name = (value or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if Path(name).suffix.lower() not in FORMATS or len(name) > 255:
        fail("DOCUMENT_FORMAT", "请选择 TXT、Markdown、DOC、DOCX 或 PDF 文件，文件名最多255字符")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        fail("DOCUMENT_FILENAME", "文件名包含控制字符")
    return name


def validate_upload(content, filename):
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".pdf":
        if not content.startswith(b"%PDF-"):
            fail("DOCUMENT_FORMAT", "文件不是有效的 PDF")
    elif suffix == ".doc":
        if not content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
            fail("DOCUMENT_FORMAT", "文件不是受支持的二进制 Word DOC")
    elif suffix == ".docx":
        if not content.startswith(b"PK\x03\x04"):
            fail("DOCUMENT_FORMAT", "文件不是有效的 Word DOCX")
    else:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError:
            fail("TEXT_ENCODING", "TXT 和 Markdown 文件需要使用 UTF-8 编码")


def docx_structure(content):
    try:
        # 只读取主文档 XML，不解包文件。限制解压大小以避免压缩炸弹。
        with ZipFile(content if isinstance(content, Path) else BytesIO(content)) as archive:
            entry = archive.getinfo("word/document.xml")
            if entry.file_size > MAX_EXTRACTED_BYTES:
                fail("DOCUMENT_TOO_LARGE", "DOCX 正文解压后超过10MB")
            with archive.open(entry) as source:
                xml = source.read(MAX_EXTRACTED_BYTES + 1)
        if len(xml) > MAX_EXTRACTED_BYTES:
            fail("DOCUMENT_TOO_LARGE", "DOCX 正文解压后超过10MB")
        # Word 主文档使用 XML。禁止 DTD 和自定义实体定义。
        encoding = "utf-16" if xml.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        xml = xml.decode(encoding)
        if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
            fail("DOCUMENT_FORMAT", "DOCX 正文包含不支持的 XML 声明")
        body = ElementTree.fromstring(xml).find(WORD_NS + "body")
        if body is None:
            fail("DOCUMENT_FORMAT", "DOCX 缺少 Word 正文")
    except (BadZipFile, KeyError, RuntimeError, UnicodeError, ElementTree.ParseError):
        fail("DOCUMENT_FORMAT", "DOCX 损坏、加密或格式不受支持")
    paragraphs = []
    locations = []
    headings = {}
    paragraph_number = 0

    def append_paragraph(paragraph, table=None):
        nonlocal paragraph_number
        paragraph_number += 1
        parts = []
        for node in paragraph.iter():
            if node.tag == WORD_NS + "t":
                parts.append(node.text or "")
            elif node.tag == WORD_NS + "tab":
                parts.append("\t")
            elif node.tag in (WORD_NS + "br", WORD_NS + "cr"):
                parts.append("\n")
        text = "".join(parts)
        style = paragraph.find(f"{WORD_NS}pPr/{WORD_NS}pStyle")
        style_id = style.get(WORD_NS + "val", "") if style is not None else ""
        outline = paragraph.find(f"{WORD_NS}pPr/{WORD_NS}outlineLvl")
        level = outline.get(WORD_NS + "val", "") if outline is not None else ""
        if level.isdigit() and int(level) < 9:
            heading_level = int(level) + 1
        elif style_id.startswith("Heading") and style_id[7:] in "123456789" and len(style_id) == 8:
            heading_level = int(style_id[7:])
        else:
            heading_level = None
        if heading_level and text.strip():
            for key in list(headings):
                if key >= heading_level:
                    del headings[key]
            headings[heading_level] = text[:200]
        locator = {"paragraph": paragraph_number, "headings": list(headings.values())}
        if table:
            locator.update(table)
        # 每个提取文本行对应同一 Word 段落或表格单元格。
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        paragraphs.extend(lines)
        locations.extend([locator] * len(lines))

    table_number = 0

    def append_table(element, parent_path=()):
        nonlocal table_number
        table_number += 1
        number = table_number
        header = []
        vertical_starts = {}
        for row, tr in enumerate(element.findall(WORD_NS + "tr"), 1):
            cells = tr.findall(WORD_NS + "tc")
            if tr.find(f"{WORD_NS}trPr/{WORD_NS}tblHeader") is not None:
                header.append(
                    " | ".join(
                        "".join(node.text or "" for node in cell.iter(WORD_NS + "t"))[:200]
                        for cell in cells[:20]
                    )
                )
            column = 1
            for cell in cells:
                location = {"table": number, "row": row, "column": column}
                merge = cell.find(f"{WORD_NS}tcPr/{WORD_NS}vMerge")
                if merge is None:
                    vertical_starts.pop(column, None)
                elif merge.get(WORD_NS + "val") == "restart":
                    vertical_starts[column] = row
                elif column in vertical_starts:
                    location["merged_from_row"] = vertical_starts[column]
                if header:
                    location["table_headers"] = header[-3:]
                if parent_path:
                    location["parent_cells"] = list(parent_path)
                for block in cell:
                    if block.tag == WORD_NS + "p":
                        append_paragraph(block, location)
                    elif block.tag == WORD_NS + "tbl":
                        if len(parent_path) >= 16:
                            fail("DOCUMENT_FORMAT", "DOCX 表格嵌套过深")
                        append_table(
                            block, (*parent_path, {"table": number, "row": row, "column": column})
                        )
                span = cell.find(f"{WORD_NS}tcPr/{WORD_NS}gridSpan")
                width = span.get(WORD_NS + "val", "") if span is not None else ""
                column += max(1, int(width)) if width.isdecimal() and len(width) < 7 else 1

    for child in body:
        if child.tag == WORD_NS + "p":
            append_paragraph(child)
        elif child.tag == WORD_NS + "tbl":
            append_table(child)
        else:
            for paragraph in child.iter(WORD_NS + "p"):
                append_paragraph(paragraph)
    if not any(text.strip() for text in paragraphs) and any(
        node.tag in (WORD_NS + "drawing", WORD_NS + "pict") for node in body.iter()
    ):
        fail("OCR_REQUIRED", "DOCX 只有图片内容，请先做 OCR 或上传可选中文字的版本")
    return "\n".join(paragraphs), locations


def word_boundaries(locations):
    previous = None
    start = 0
    for index, location in enumerate(locations):
        group = (location["headings"], location.get("table"), location.get("row"))
        if group != previous or (index - start >= 30 and location.get("table") is None):
            yield index
            start = index
            previous = group


def word_fragments(block, budget=2048):
    # UTF-8 bytes provide a conservative budget for byte-based tokenizers.
    start = 0
    used = 0
    for index, char in enumerate(block):
        size = len(char.encode("utf-8"))
        if used + size > budget:
            yield start, block[start:index]
            start, used = index, 0
        used += size
    if start < len(block):
        yield start, block[start:]


def docx_text(content):
    return docx_structure(content)[0]


def doc_text(content):
    antiword = shutil.which("antiword")
    soffice = shutil.which("soffice.com") or shutil.which("soffice")
    if not soffice and os.name == "nt":
        installed = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        installed = installed / "LibreOffice/program/soffice.com"
        if installed.is_file():
            soffice = str(installed)
    if not antiword and not soffice:
        fail("DOC_PARSER_MISSING", "DOC 解析需要 Antiword 或 LibreOffice，请安装后重试")
    with TemporaryDirectory(prefix="praxis-doc-") as directory:
        root = Path(directory)
        source = root / "source.doc"
        if isinstance(content, Path) and antiword:
            source = content
        elif isinstance(content, Path):
            shutil.copyfile(content, source)
        else:
            source.write_bytes(content)
        output = root / "source.txt"
        try:
            if antiword:
                with output.open("wb") as stream:
                    subprocess.run(
                        [antiword, "-m", "UTF-8.txt", str(source)],
                        stdout=stream,
                        stderr=subprocess.DEVNULL,
                        check=True,
                        timeout=30,
                    )
            else:
                # 独立用户配置目录，避免复用用户正在运行的 LibreOffice 实例。
                subprocess.run(
                    [
                        soffice,
                        f"-env:UserInstallation={(root / 'profile').as_uri()}",
                        "--headless",
                        "--convert-to",
                        "txt:Text (encoded):UTF8",
                        "--outdir",
                        directory,
                        str(source),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=30,
                )
            with output.open("rb") as stream:
                result = stream.read(MAX_EXTRACTED_BYTES + 1)
            if len(result) > MAX_EXTRACTED_BYTES:
                fail("DOCUMENT_TOO_LARGE", "DOC 提取正文超过10MB")
            return result.decode("utf-8-sig")
        except (OSError, subprocess.SubprocessError, UnicodeError):
            fail("DOC_PARSE_FAILED", "DOC 解析失败，请检查文件是否损坏或加密")


def ocr_pdf_page(content, page):
    renderer, ocr = shutil.which("pdftoppm"), shutil.which("tesseract")
    if not renderer or not ocr:
        fail("OCR_REQUIRED", f"PDF 第 {page} 页没有文字层，请安装 Poppler 和 Tesseract OCR")
    try:
        image = subprocess.run(
            [
                renderer,
                "-f",
                str(page),
                "-l",
                str(page),
                "-r",
                "150",
                "-scale-to",
                "2400",
                "-singlefile",
                "-png",
                str(content) if isinstance(content, Path) else "-",
            ],
            input=None if isinstance(content, Path) else content,
            check=True,
            capture_output=True,
            timeout=20,
        ).stdout
        result = subprocess.run(
            [ocr, "stdin", "stdout", "-l", os.getenv("PDF_OCR_LANG", "chi_sim+eng"), "tsv"],
            input=image,
            check=True,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        fail("PDF_OCR_FAILED", f"PDF 第 {page} 页 OCR 失败，请检查语言包和处理耗时")
    groups = {}
    for item in csv.DictReader(result.stdout.decode("utf-8").splitlines(), delimiter="\t"):
        if item["level"] == "5" and item["text"].strip():
            key = tuple(item[field] for field in ("block_num", "par_num", "line_num"))
            groups.setdefault(key, []).append(item)
    evidence = []
    for words in groups.values():
        boxes = [
            tuple(int(word[field]) for field in ("left", "top", "width", "height"))
            for word in words
        ]
        evidence.append(
            (
                re.sub(
                    r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])",
                    "",
                    " ".join(word["text"] for word in words),
                ),
                {
                    "block_type": "ocr_text",
                    "bbox_unit": "rendered_pixel",
                    "bbox": [
                        min(x for x, _, _, _ in boxes),
                        min(y for _, y, _, _ in boxes),
                        max(x + w for x, _, w, _ in boxes),
                        max(y + h for _, y, _, h in boxes),
                    ],
                },
            )
        )
    return evidence


def pdf_structure(content):
    from app.config import get_settings

    if get_settings().pdf_layout or isinstance(content, Path):
        from app.services.pdf_layout import extract

        structured, locations = extract(content, ocr_pdf_page)
        if structured:
            return structured, locations
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    lines, locations = [], []
    size = 0
    try:
        reader = PdfReader(str(content) if isinstance(content, Path) else BytesIO(content))
        if reader.is_encrypted:
            fail("PDF_ENCRYPTED", "请上传已解密的 PDF")
        for number, page in enumerate(reader.pages, 1):
            page_lines = (page.extract_text() or "").strip().splitlines()
            blocks = [{"block_type": "native_text"} for _ in page_lines]
            if not page_lines:
                evidence = ocr_pdf_page(content, number)
                if not evidence:
                    continue
                page_lines, blocks = zip(*evidence)
            size += sum(len(line.encode("utf-8")) + 1 for line in page_lines)
            if size > MAX_EXTRACTED_BYTES:
                fail("DOCUMENT_TOO_LARGE", "PDF 提取正文超过10MB")
            lines.extend(page_lines)
            locations.extend(
                {**block, "page": number, "page_line": index}
                for index, block in enumerate(blocks, 1)
            )
    except (PyPdfError, ValueError, OSError, RecursionError):
        fail("PDF_PARSE_FAILED", "PDF 解析失败，请检查文件是否损坏")
    if not lines:
        fail("OCR_REQUIRED", "PDF 未识别到文字，请检查扫描清晰度或上传文字版")
    return "\n".join(lines), locations


def extract(content, filename):
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".docx":
        return docx_text(content)
    if suffix == ".doc":
        return doc_text(content)
    if suffix == ".pdf":
        return pdf_structure(content)[0]
    if isinstance(content, Path):
        with content.open("rb") as stream:
            content = stream.read(MAX_EXTRACTED_BYTES + 1)
        if len(content) > MAX_EXTRACTED_BYTES:
            fail("DOCUMENT_TOO_LARGE", "TXT 或 Markdown 正文超过 10 MB，请拆分后索引")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        fail("TEXT_ENCODING", "TXT 和 Markdown 文件需要使用 UTF-8 编码")
