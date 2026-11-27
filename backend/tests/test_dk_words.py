from types import SimpleNamespace

from app.services import dk_words


def test_dk_entries_preserve_shared_topics_and_printed_page_references(monkeypatch):
    contents = "Contents\n6 Family\nCooking 12\n20 Travel"
    index = "allergy n 13, 22\napp n 33\nopen adj 39\nunknown n 41"
    pages = [SimpleNamespace(extract_text=lambda: "") for _ in range(44)]
    pages[2].extract_text = lambda: contents
    pages[3].extract_text = lambda: "32 Work\nIndex 40"
    pages[40].extract_text = lambda: index
    monkeypatch.setattr(dk_words, "PdfReader", lambda source: SimpleNamespace(pages=pages))

    assert dk_words.extract_dk_entries(None) == [
        {"word": "allergy", "pages": [13, 22], "categories": ["Cooking", "Travel"]},
        {"word": "app", "pages": [33], "categories": ["Work"]},
        {"word": "open", "pages": [39], "categories": ["Work"]},
        {"word": "unknown", "pages": [41], "categories": []},
    ]

    pages[3].extract_text = lambda: "32 Work\n34 Culture"
    assert all(not item["categories"] for item in dk_words.extract_dk_entries(None))
