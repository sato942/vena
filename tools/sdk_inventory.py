# SPDX-License-Identifier: AGPL-3.0-only
"""Check the coverage index against installed declarations without loading the core."""
import ast
from collections import Counter
from importlib.metadata import distribution
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def declared_tags(module, name):
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return set(ast.literal_eval(node.value.slice))
    raise ValueError(f"Missing tag declaration {name}")


def main():
    dist = distribution("simplex-chat")
    version = f"simplex-chat=={dist.version}"
    if version not in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        raise SystemExit("Use the SDK version in requirements.txt.")

    def source(name):
        file = dist.locate_file(f"simplex_chat/{name}.py")
        return ast.parse(file.read_text(encoding="utf8"))

    commands = {
        node.name for node in source("types/_commands").body
        if isinstance(node, ast.ClassDef)
    }
    responses = declared_tags(source("types/_responses"), "ChatResponse_Tag")
    events = declared_tags(source("types/_events"), "ChatEvent_Tag")
    doc = (ROOT / "docs/sdk-parity.md").read_text(encoding="utf8")
    names = Counter()
    for row in doc.splitlines():
        if row.startswith("| ") and row.split("|")[2].strip() in {"Available", "Partial", "Open"}:
            names.update(re.findall(r"`(\w+)`", row.split("|")[3]))
    print(f"{version} · {len(commands)} commands · {len(responses)} responses · {len(events)} events")
    missing = sorted(commands - names.keys())
    extra = sorted(names.keys() - commands)
    duplicates = sorted(k for k, count in names.items() if count > 1)
    if missing or extra or duplicates:
        raise SystemExit(f"Missing {missing}, unexpected {extra}, repeated {duplicates}")
    print("Every command is listed once. Runtime behavior requires separate tests.")


if __name__ == "__main__":
    main()
