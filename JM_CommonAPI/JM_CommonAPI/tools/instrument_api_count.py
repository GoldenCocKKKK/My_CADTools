#!/usr/bin/env python3
"""Insert API_COUNT macros into project cpp files."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]

SIGNATURE = re.compile(
    r"^(?P<sig>(?:[\w:<>\s\*&]+\s+)?(?P<name>(?:[A-Z][A-Za-z0-9_]*::)?~?[A-Za-z_][A-Za-z0-9_]*)\s*\([^;]*\)\s*(?:const)?\s*)$"
)

NEW_EXPR = re.compile(r"^(\s*)(\w[\w:<>\s\*&]*\s*=\s*)?new\s+([A-Za-z_][A-Za-z0-9_]*)\s*(\(|;)")


def is_project_free_function(name: str, file_name: str) -> bool:
    if "::" in name:
        return False
    if file_name in {"API.cpp", "helloworld.cpp", "rxentrypoint.cpp"}:
        return True
    return False


def insert_after_open_brace(lines: list[str], brace_index: int, text: str) -> bool:
    if brace_index + 1 >= len(lines):
        return False
    if "API_COUNT_" in lines[brace_index + 1]:
        return False
    lines.insert(brace_index + 1, text)
    return True


def macro_for_signature(sig_line: str, file_name: str) -> str | None:
    match = SIGNATURE.match(sig_line.strip())
    if not match:
        return None

    name = match.group("name")
    indent = "\t" if sig_line.startswith("\t") else "    "

    if "::" in name:
        cls, method = name.split("::", 1)
        if method == cls:
            return f"{indent}API_COUNT_INSTANCE({cls});\n"
        return f"{indent}API_COUNT_METHOD({cls});\n"

    if is_project_free_function(name, file_name):
        return f"{indent}API_COUNT_FUNC();\n"

    return None


def instrument_file(path: Path) -> bool:
    if path.name in {"API_Count.cpp", "pch.cpp", "JM_CommonAPI.cpp"}:
        return False

    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
    changed = False
    i = 0

    while i < len(lines):
        stripped = lines[i].rstrip("\r\n")

        if stripped.endswith("{") and i > 0:
            prev = lines[i - 1].rstrip("\r\n")
            combined = prev + " {"
            macro = macro_for_signature(prev, path.name) or macro_for_signature(combined, path.name)
            if macro and insert_after_open_brace(lines, i, macro):
                changed = True
                i += 2
                continue

        if stripped == "{" and i > 0:
            macro = macro_for_signature(lines[i - 1].rstrip("\r\n"), path.name)
            if macro and insert_after_open_brace(lines, i, macro):
                changed = True
                i += 2
                continue

        new_match = NEW_EXPR.match(stripped)
        if new_match and "API_COUNT_INSTANCE" not in stripped:
            cls = new_match.group(3)
            indent = new_match.group(1) or ""
            if i + 1 < len(lines) and f"API_COUNT_INSTANCE({cls})" in lines[i + 1]:
                i += 1
                continue
            lines.insert(i + 1, f"{indent}API_COUNT_INSTANCE({cls});\n")
            changed = True
            i += 2
            continue

        i += 1

    if changed:
        path.write_text("".join(lines), encoding="utf-8")
    return changed


def main() -> None:
    updated = []
    for path in sorted(PROJECT_DIR.glob("*.cpp")):
        if instrument_file(path):
            updated.append(path.name)
    print("Instrumented:", ", ".join(updated) if updated else "none")


if __name__ == "__main__":
    main()
