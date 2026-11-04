import hashlib
import json

import pytest

from scripts.backup import safe_db, verify


def test_manifest_detects_tampering_and_extra_files(tmp_path):
    content = tmp_path / "database.dump"
    content.write_bytes(b"backup fixture")
    manifest = {
        "format": "praxis-backup-v1",
        "files": {"database.dump": hashlib.sha256(content.read_bytes()).hexdigest()},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert verify(tmp_path)["format"] == "praxis-backup-v1"
    (tmp_path / "unexpected.txt").write_text("not listed", encoding="utf-8")
    with pytest.raises(ValueError):
        verify(tmp_path)
    (tmp_path / "unexpected.txt").unlink()
    content.write_bytes(b"corrupted")
    with pytest.raises(ValueError):
        verify(tmp_path)


@pytest.mark.parametrize("name", ["bad-name", "db;DROP DATABASE praxis", "../praxis", "UPPER"])
def test_restore_database_identifier_validation(name):
    with pytest.raises(ValueError):
        safe_db(name)
