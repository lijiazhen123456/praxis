"""默认只列出超过24小时、数据库无引用的文件。--apply才删除。"""

import argparse
import time

from sqlalchemy import select

from app.db import SessionLocal
from app.models.v0 import ArtifactVersion, Document
from app.services.objects import LocalObjectStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    store = LocalObjectStore()
    with SessionLocal() as session:
        referenced = set(
            session.scalars(
                select(ArtifactVersion.object_key).where(ArtifactVersion.object_key.is_not(None))
            )
        )
        referenced.update(
            session.scalars(select(Document.object_key).where(Document.object_key.is_not(None)))
        )
    count = 0
    if store.root.exists():
        for path in store.root.glob("*/*"):
            key = path.relative_to(store.root).as_posix()
            if (
                path.is_file()
                and not path.is_symlink()
                and key not in referenced
                and path.stat().st_mtime < time.time() - 86400
            ):
                store.path(key)  # 再次校验边界
                count += 1
                print(key)
                if args.apply:
                    store.delete(key)
    print(f"无引用旧文件：{count}；已删除：{bool(args.apply)}")


if __name__ == "__main__":
    main()
