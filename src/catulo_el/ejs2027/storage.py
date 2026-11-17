"""Canonical artifacts and content verification."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def digest(value):
    return sha256(json_bytes(value)).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def write_bytes(path, data, *, immutable=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(data)
    try:
        if immutable:
            # A hard link publishes the completed file without replacing an existing artifact.
            path.hardlink_to(temporary)
        else:
            temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value, *, immutable=True):
    write_bytes(path, json_bytes(value), immutable=immutable)


def read_poems(directory, poem_ids):
    return {poem: (Path(directory) / f"{poem}.txt").read_text(encoding="utf-8-sig")
            for poem in sorted(set(poem_ids))}
