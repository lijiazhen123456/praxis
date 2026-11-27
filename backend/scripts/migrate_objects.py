"""Copy local objects to MinIO without changing database keys or deleting originals."""

import argparse
import hashlib

from app.services.objects import LocalObjectStore, MinioObjectStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source, target = LocalObjectStore(), MinioObjectStore()
    copied = 0
    for key, _ in source.entries():
        content = source.read(key)
        if args.apply:
            target.write(key, content)
            target.read(key, hashlib.sha256(content).hexdigest())
        copied += 1
    print({"objects": copied, "verified_copy": args.apply})


if __name__ == "__main__":
    main()
