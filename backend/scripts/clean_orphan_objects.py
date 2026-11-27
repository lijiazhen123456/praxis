"""默认只列出超过24小时、数据库无引用的文件。--apply才删除。"""

import argparse
import time

from sqlalchemy import select

from app.db import BackgroundSession
from app.models.learning import LearningSource
from app.models.v0 import ArtifactVersion, Document, DocumentFileVersion
from app.services.objects import object_store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    store = object_store()
    with BackgroundSession() as session:
        referenced = set(
            session.scalars(
                select(ArtifactVersion.object_key).where(ArtifactVersion.object_key.is_not(None))
            )
        )
        referenced.update(
            session.scalars(select(Document.object_key).where(Document.object_key.is_not(None)))
        )
        referenced.update(session.scalars(select(LearningSource.object_key)))
        referenced.update(
            session.scalars(
                select(DocumentFileVersion.object_key).where(
                    DocumentFileVersion.object_key.is_not(None)
                )
            )
        )
    count = 0
    for key, modified in store.entries():
        if key not in referenced and modified < time.time() - 86400:
            count += 1
            print(key)
            if args.apply:
                store.delete(key)
    print(f"无引用旧文件：{count}；已删除：{bool(args.apply)}")


if __name__ == "__main__":
    main()
