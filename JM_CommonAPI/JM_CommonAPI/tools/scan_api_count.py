#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scan JM_CommonAPI source and populate desktop API_Count.json."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

DEFAULT_SCAN_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path(os.environ.get("USERPROFILE", "")) / "Desktop" / "API_Count.json"
DEFAULT_EXCLUDE_HEADERS = {"Resource.h", "targetver.h", "framework.h"}

SKIP_CALL_WORDS = {
    "if", "for", "while", "switch", "case", "return", "sizeof", "alignof",
    "static_cast", "dynamic_cast", "reinterpret_cast", "const_cast",
    "catch", "throw", "try", "else", "do", "goto", "break", "continue",
    "decltype", "typeid", "noexcept", "co_await", "co_return", "co_yield",
    "class", "struct", "union", "enum", "template", "typename", "operator",
    "new", "delete", "using", "namespace",
    "API_COUNT_FUNC", "API_COUNT_METHOD", "API_COUNT_INSTANCE",
    "__declspec", "_T",
}

NEW_PATTERN = re.compile(
    r"\bnew\s+(?P<class>(?:[A-Za-z_][\w:]*::)?[A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|(?=[;,\s]))"
)

STACK_INSTANCE_PATTERN = re.compile(
    r"(?:^|[;{}])\s*"
    r"(?P<class>(?:const\s+)?(?:[A-Z][\w:]*::)?[A-Z][A-Za-z0-9_]*)\s+"
    r"(?P<var>[A-Za-z_][A-Za-z0-9_]*)\s*"
    r"(?P<tail>[;=({])",
    re.MULTILINE,
)

SCOPE_CALL_PATTERN = re.compile(
    r"\b(?P<class>(?:[A-Za-z_][\w:]*::)?[A-Za-z_][A-Za-z0-9_]*)\s*::\s*"
    r"(?P<method>~?[A-Za-z_][A-Za-z0-9_]*)\s*\("
)

MEMBER_CALL_PATTERN = re.compile(
    r"(?P<obj>[A-Za-z_][A-Za-z0-9_]*)\s*(?:->|\.)\s*"
    r"(?P<method>~?[A-Za-z_][A-Za-z0-9_]*)\s*\("
)

FREE_CALL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_:])(?P<func>[A-Za-z_][A-Za-z0-9_]*)\s*\("
)

DECL_PATTERN = re.compile(
    r"(?:^|[;{})\n])\s*"
    r"(?:(?:const|static|volatile|extern)\s+)*"
    r"(?P<type>(?:std::)?[A-Z][\w:<>]*)\s*"
    r"(?P<ptr>(?:const\s*)?[\*&]*)?\s*"
    r"(?P<var>[A-Za-z_][A-Za-z0-9_]*)\s*"
    r"(?:=|;|,|\)|\[)",
    re.MULTILINE,
)

PARAM_DECL_PATTERN = re.compile(
    r"(?:^|[,(])\s*"
    r"(?:(?:const|static|volatile)\s+)*"
    r"(?P<type>(?:std::)?[A-Z][\w:<>]*)\s*"
    r"(?P<ptr>(?:const\s*)?[\*&]*)?\s*"
    r"(?P<var>[A-Za-z_][A-Za-z0-9_]*)\s*(?:=|,|\))",
)

KNOWN_SDK_RETURN_TYPES: dict[str, str] = {
    "acdbHostApplicationServices": "AcDbHostApplicationServices",
    "acdbCurDwg": "AcDbDatabase",
    "acgsGetGsManager": "AcGsManager",
    "CDC::FromHandle": "CDC",
    "CStringA": "CStringA",
}


def collect_source_files(scan_dirs: list[Path], recursive: bool) -> list[Path]:
    files: list[Path] = []
    patterns = ("*.cpp", "*.h", "*.hpp", "*.cxx", "*.cc")

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            raise FileNotFoundError(f"Scan path does not exist: {scan_dir}")

        for pattern in patterns:
            matched = scan_dir.rglob(pattern) if recursive else scan_dir.glob(pattern)
            for path in matched:
                if path.name in DEFAULT_EXCLUDE_HEADERS:
                    continue
                if path.is_file():
                    files.append(path)

    return sorted(set(files))


def read_sources(scan_dirs: list[Path], recursive: bool) -> str:
    chunks: list[str] = []
    for path in collect_source_files(scan_dirs, recursive):
        chunks.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(chunks)


def strip_comments_and_strings(text: str) -> str:
    result: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("//", i):
            i = text.find("\n", i)
            if i == -1:
                break
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = end + 2 if end != -1 else n
            continue
        if text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 2
                else:
                    i += 1
            i += 1
            continue
        if text[i] == "'":
            i += 1
            while i < n and text[i] != "'":
                if text[i] == "\\":
                    i += 2
                else:
                    i += 1
            i += 1
            continue
        result.append(text[i])
        i += 1
    return "".join(result)


def normalize_type(type_name: str) -> str:
    return type_name.replace("const ", "").strip()


def build_type_map(clean_source: str) -> dict[str, str]:
    type_map: dict[str, str] = {}
    for pattern in (DECL_PATTERN, PARAM_DECL_PATTERN):
        for match in pattern.finditer(clean_source):
            cls = normalize_type(match.group("type"))
            var = match.group("var")
            if var and cls and var not in SKIP_CALL_WORDS:
                type_map[var] = cls
    return type_map


def is_function_call_not_instance(cls: str, var: str, tail: str, type_map: dict[str, str]) -> bool:
    if tail != "(":
        return False
    if cls in type_map or cls.startswith(("Ac", "C", "std")):
        return False
    return var[0].islower()


def collect_classes(clean_source: str, type_map: dict[str, str]) -> list[str]:
    classes: list[str] = []
    for match in NEW_PATTERN.finditer(clean_source):
        classes.append(match.group("class"))
    for match in STACK_INSTANCE_PATTERN.finditer(clean_source):
        cls = match.group("class").replace("const ", "").strip()
        var = match.group("var")
        tail = match.group("tail")
        if cls in SKIP_CALL_WORDS:
            continue
        if is_function_call_not_instance(cls, var, tail, type_map):
            continue
        classes.append(cls)
    return classes


def span_inside(inner: tuple[int, int], outer: tuple[int, int]) -> bool:
    return inner[0] >= outer[0] and inner[1] <= outer[1]


def collect_methods_and_functions(clean_source: str, type_map: dict[str, str]) -> tuple[list[str], list[str]]:
    scope_spans = [(m.start(), m.end()) for m in SCOPE_CALL_PATTERN.finditer(clean_source)]
    member_spans = [(m.start(), m.end()) for m in MEMBER_CALL_PATTERN.finditer(clean_source)]

    method_events: list[tuple[int, str]] = []
    function_events: list[tuple[int, str]] = []

    for match in SCOPE_CALL_PATTERN.finditer(clean_source):
        cls = match.group("class")
        method = match.group("method")
        method_events.append((match.start(), f"{cls}::{method}"))

    for match in MEMBER_CALL_PATTERN.finditer(clean_source):
        obj = match.group("obj")
        method = match.group("method")
        if method in SKIP_CALL_WORDS:
            continue
        cls = type_map.get(obj) or KNOWN_SDK_RETURN_TYPES.get(obj)
        name = f"{cls}::{method}" if cls else method
        method_events.append((match.start(), name))

    for match in FREE_CALL_PATTERN.finditer(clean_source):
        func = match.group("func")
        if func in SKIP_CALL_WORDS:
            continue
        if match.start() > 0 and clean_source[match.start() - 1] == ":":
            continue
        span = (match.start(), match.end())
        if any(span_inside(span, outer) for outer in scope_spans):
            continue
        if any(span_inside(span, outer) for outer in member_spans):
            continue
        function_events.append((match.start(), func))

    method_events.sort(key=lambda item: item[0])
    function_events.sort(key=lambda item: item[0])
    return [name for _, name in method_events], [name for _, name in function_events]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scan C++ source and write API_Count.json with classes/functions/methods."
    )
    parser.add_argument(
        "-i", "--input",
        dest="scan_dirs",
        nargs="+",
        default=[str(DEFAULT_SCAN_DIR)],
        help="Source directory to scan. Can be specified multiple times.",
    )
    parser.add_argument(
        "-o", "--output",
        default=str(DEFAULT_OUTPUT),
        help="Output JSON file path.",
    )
    parser.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="Recursively scan subdirectories.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    scan_dirs = [Path(path).resolve() for path in args.scan_dirs]
    output_path = Path(args.output).resolve()

    source = read_sources(scan_dirs, args.recursive)
    clean_source = strip_comments_and_strings(source)
    type_map = build_type_map(clean_source)

    classes = collect_classes(clean_source, type_map)
    methods, functions = collect_methods_and_functions(clean_source, type_map)

    payload = {
        "classes": classes,
        "functions": functions,
        "methods": methods,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    scanned_files = collect_source_files(scan_dirs, args.recursive)
    print(f"Scan dirs:   {', '.join(str(p) for p in scan_dirs)}")
    print(f"Recursive:   {args.recursive}")
    print(f"Files:       {len(scanned_files)}")
    print(f"Wrote:       {output_path}")
    print(f"  classes:   {len(classes)}")
    print(f"  functions: {len(functions)}")
    print(f"  methods:   {len(methods)}")


if __name__ == "__main__":
    main()
