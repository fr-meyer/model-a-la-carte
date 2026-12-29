"""Durable JSON publication. Stage locally, then expose a complete file in one step."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def publish_json(path: Path, payload: Any, *, preserve: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".staging-", delete=False
    ) as stream:
        staged = Path(stream.name)
        try:
            json.dump(payload, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            target = path
            if preserve:
                # link(2) fails if a concurrent writer already claimed the name.
                suffix = 0
                while True:
                    try:
                        os.link(staged, target)
                        break
                    except FileExistsError:
                        suffix += 1
                        target = path.with_name(f"{path.stem}-{suffix:06d}{path.suffix}")
            else:
                os.replace(staged, target)
            if os.name == "posix":
                directory = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            return target
        finally:
            staged.unlink(missing_ok=True)
