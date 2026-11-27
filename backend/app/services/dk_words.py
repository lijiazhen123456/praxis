import re
from bisect import bisect_right

from pypdf import PdfReader


def _contents(reader):
    """Read printed page numbers from the first pages of a textual contents table."""
    starts = {}
    reading = False
    for page in reader.pages[:10]:
        lines = page.extract_text().splitlines()
        heading = next(
            (
                index
                for index, line in enumerate(lines)
                if line.strip().casefold() in {"contents", "table of contents"}
            ),
            None,
        )
        if heading is not None:
            reading = True
            lines = lines[heading + 1 :]
        if not reading:
            continue
        previous_count = len(starts)
        for line in lines:
            line = line.strip()
            match = re.fullmatch(r"(\d{1,3})\s+([A-Za-z][^\d]{1,89})", line)
            if match:
                number, title = match.groups()
            else:
                match = re.fullmatch(r"([A-Za-z][^\d]{1,89}?)\s+\.{0,}\s*(\d{1,3})", line)
                if not match:
                    continue
                title, number = match.groups()
            number = int(number)
            if 5 <= number <= len(reader.pages):
                title = title.strip(" .")
                starts.setdefault(number, title)
                if title.casefold() == "index":
                    return sorted(starts.items()) if len(starts) >= 5 else []
        if heading is None and len(starts) == previous_count:
            break
    # An incomplete contents table could put every later entry in its last section.
    return []


def extract_dk_entries(source):
    reader = PdfReader(source)
    entry = re.compile(
        r"(.+?)\s+(?:n|v|adj|adv|prep|phr|excl|pron|conj|det|interj|num)\s+(\d{2,3}(?:\s*,\s*\d{2,3})*)"
    )
    words = {}
    for page in reader.pages[-35:]:
        pending = ""
        for line in page.extract_text().splitlines():
            match = entry.fullmatch(line.strip())
            if match:
                phrase = (
                    " ".join((pending + " " + match[1]).split())
                    if line.startswith(" ") and pending
                    else match[1].strip()
                )
                if phrase[0].isalpha() and len(phrase) < 85:
                    key = phrase.casefold()
                    item = words.setdefault(key, {"word": phrase, "pages": set()})
                    item["pages"].update(map(int, re.findall(r"\d{2,3}", match[2])))
            pending = "" if match else line.strip()
    contents = _contents(reader) if words else []
    section_starts = [page for page, _ in contents]
    entries = []
    for _, item in sorted(words.items()):
        pages = sorted(item["pages"])
        categories = {}
        for page in pages:
            position = bisect_right(section_starts, page) - 1
            if position >= 0:
                _, title = contents[position]
                if title.casefold() not in {"index", "acknowledgments", "acknowledgements"}:
                    categories[title] = None
        entries.append({"word": item["word"], "pages": pages, "categories": list(categories)})
    return entries


def extract_dk_words(source):
    return [item["word"] for item in extract_dk_entries(source)]
