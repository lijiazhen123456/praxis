import hashlib
import re
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from app.config import get_settings
from app.services.common import fail

DOCUMENT_UPLOAD_LIMIT = 1024**3
BLOCK_SIZE = 1024**2


def file_info(stream):
    stream.seek(0)
    digest = hashlib.sha256()
    size = 0
    while block := stream.read(BLOCK_SIZE):
        size += len(block)
        if size > DOCUMENT_UPLOAD_LIMIT:
            fail("UPLOAD_SIZE", "资料不能超过 1 GB", 413)
        digest.update(block)
    stream.seek(0)
    if not size:
        fail("UPLOAD_SIZE", "资料文件为空")
    return size, digest.hexdigest()


def file_blocks(stream):
    while block := stream.read(BLOCK_SIZE):
        yield block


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

    def put_file(self, workspace_id, stream, size):
        key = f"{workspace_id.hex}/{uuid4().hex}"
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            for block in file_blocks(stream):
                output.write(block)
        stream.seek(0)
        return key

    @contextmanager
    def materialize(self, key, expected_hash=None):
        path = self.path(key)
        if not path.is_file():
            fail("OBJECT_MISSING", "附件缺失", 404)
        if expected_hash:
            with path.open("rb") as stream:
                if file_info(stream)[1] != expected_hash:
                    fail("OBJECT_HASH_MISMATCH", "文件完整性校验失败", 409)
        yield path

    def delete(self, key: str):
        self.path(key).unlink(missing_ok=True)

    def entries(self):
        if self.root.exists():
            for path in self.root.glob("*/*"):
                if path.is_file() and not path.is_symlink():
                    yield path.relative_to(self.root).as_posix(), path.stat().st_mtime


class MinioObjectStore:
    def __init__(self):
        from minio import Minio

        settings = get_settings()
        if not settings.minio_access_key or not settings.minio_secret_key:
            fail("OBJECT_CONFIG", "请配置 MinIO 访问凭据", 503)
        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key.get_secret_value(),
            secret_key=settings.minio_secret_key.get_secret_value(),
            secure=settings.minio_secure,
        )
        self.bucket = settings.minio_bucket

    def validate(self, key):
        if not re.fullmatch(r"[0-9a-f]{32}/[0-9a-f]{32}", key):
            fail("INVALID_OBJECT_KEY", "文件定位无效")

    def write(self, key, content):
        self.validate(key)
        self.client.put_object(
            self.bucket,
            key,
            BytesIO(content),
            len(content),
            content_type="application/octet-stream",
        )

    def put(self, workspace_id, content):
        if not content or len(content) > get_settings().max_upload_bytes:
            fail("UPLOAD_SIZE", "文件为空或超过10MB限制")
        key = f"{workspace_id.hex}/{uuid4().hex}"
        self.write(key, content)
        return key, hashlib.sha256(content).hexdigest()

    def read(self, key, expected_hash=None):
        from minio.error import S3Error

        self.validate(key)
        try:
            response = self.client.get_object(self.bucket, key)
        except S3Error as exc:
            if exc.code == "NoSuchKey":
                fail("OBJECT_MISSING", "附件缺失，请检查备份或重新提交", 404)
            raise
        try:
            content = response.read(get_settings().max_upload_bytes + 1)
        finally:
            response.close()
            response.release_conn()
        if len(content) > get_settings().max_upload_bytes:
            fail("UPLOAD_SIZE", "文件超过大小限制", 409)
        if expected_hash and hashlib.sha256(content).hexdigest() != expected_hash:
            fail("OBJECT_HASH_MISMATCH", "文件完整性校验失败", 409)
        return content

    def delete(self, key):
        self.validate(key)
        self.client.remove_object(self.bucket, key)

    def put_file(self, workspace_id, stream, size):
        key = f"{workspace_id.hex}/{uuid4().hex}"
        self.client.put_object(
            self.bucket, key, stream, size, content_type="application/octet-stream"
        )
        stream.seek(0)
        return key

    @contextmanager
    def materialize(self, key, expected_hash=None):
        self.validate(key)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "document"
            self.client.fget_object(self.bucket, key, str(path))
            if expected_hash:
                with path.open("rb") as stream:
                    if file_info(stream)[1] != expected_hash:
                        fail("OBJECT_HASH_MISMATCH", "文件完整性校验失败", 409)
            yield path

    def entries(self):
        for obj in self.client.list_objects(self.bucket, recursive=True):
            if re.fullmatch(r"[0-9a-f]{32}/[0-9a-f]{32}", obj.object_name):
                yield obj.object_name, obj.last_modified.timestamp()


def object_store():
    return MinioObjectStore() if get_settings().object_backend == "minio" else LocalObjectStore()


def stream_object(key, digest):
    with object_store().materialize(key, digest) as path, path.open("rb") as stream:
        yield from file_blocks(stream)
