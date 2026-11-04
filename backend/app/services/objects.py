import hashlib
import re
from pathlib import Path
from uuid import UUID, uuid4

from app.config import get_settings
from app.services.common import fail


class LocalObjectStore:
    def __init__(self):
        self.root = get_settings().object_root.resolve()

    def path(self, key: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}/[0-9a-f]{32}", key):
            fail("INVALID_OBJECT_KEY", "文件定位无效")
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            fail("INVALID_OBJECT_KEY", "文件定位无效")
        return path

    def put(self, workspace_id: UUID, content: bytes) -> tuple[str, str]:
        if not content or len(content) > get_settings().max_upload_bytes:
            fail("UPLOAD_SIZE", "文件为空或超过10MB限制")
        key = f"{workspace_id.hex}/{uuid4().hex}"
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(content)
        return key, hashlib.sha256(content).hexdigest()

    def read(self, key: str, expected_hash: str | None = None) -> bytes:
        path = self.path(key)
        if not path.is_file():
            fail("OBJECT_MISSING", "附件缺失，请检查备份或重新提交", 404)
        content = path.read_bytes()
        if expected_hash and hashlib.sha256(content).hexdigest() != expected_hash:
            fail("OBJECT_HASH_MISMATCH", "文件完整性校验失败", 409)
        return content

    def delete(self, key: str):
        self.path(key).unlink(missing_ok=True)
