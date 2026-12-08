"""Owner-scoped optional comparison records, separate from original runs."""
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding='utf8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ComparisonStore:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def folder(self, owner, key):
        if not isinstance(owner, str) or not owner:
            raise ValueError('LOCAL_SESSION_REQUIRED')
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{32}', key):
            raise ValueError('INVALID_COMPARISON_ID')
        return self.root / sha256(owner.encode()).hexdigest() / key
