#!/usr/bin/env python3
"""Compare the current backend route surface with the Sprint 1 draft.

This checks only HTTP methods and path shapes. Matching routes can still have
incompatible parameters, request bodies, responses, or authentication.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from server.main import app  # noqa: E402

METHODS = {"get", "post", "put", "patch", "delete"}
TARGET = ROOT / "docs/frontend-redesign/api/openapi-draft.json"


def shape(path: str) -> str:
    return re.sub(r"\{[^{}]+\}", "{}", path.removeprefix("/api/v1"))


def operations(spec: dict, *, runtime: bool = False) -> set[tuple[str, str]]:
    return {
        (shape(path), method)
        for path, item in spec["paths"].items()
        for method in item
        if method in METHODS and (not runtime or path.startswith("/api/v1/"))
    }


def main() -> None:
    current = operations(app.openapi(), runtime=True)
    target_spec = json.loads(TARGET.read_text())
    target = operations(target_spec)
    domains = Counter()
    matched = Counter()
    for path, item in target_spec["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            domain = operation["tags"][0]
            domains[domain] += 1
            matched[domain] += (shape(path), method) in current

    print("Method + path-shape comparison only; DTO and behavior are not checked.")
    print(f"Current backend: {len(current)} operations")
    print(f"Sprint 1 draft: {len(target)} operations")
    print(f"Exact surface matches: {len(current & target)}")
    print(f"Target without exact surface match: {len(target - current)}")
    print(f"Current backend without exact target match: {len(current - target)}")
    for domain in sorted(domains):
        print(f"  {domain}: {matched[domain]}/{domains[domain]} exact surface matches")


if __name__ == "__main__":
    main()
