"""Regenerate the combined ontology files (canonical, raw, provenance, and per-platform) from split source files.

ontology-combined*.ttl and src/platforms/<name>/<name>-combined.ttl are generated artifacts
kept for tools and CI that expect a single file per ontology (SHACL validation, releases).
Never edit combined files by hand.
"""

import argparse
import re
import sys
from pathlib import Path

ONTOLOGY_DIR = Path("src/ontology")
PLATFORMS_DIR = Path("src/platforms")

PREFIX_RE = re.compile(r"^@prefix\s+([\w-]*):\s*<([^>]*)>\s*\.\s*$")

SHARED_FILES = [
    "ontology-definitions-canonical.ttl",
    "ontology-enumerations-canonical.ttl",
]

# Vocabulary only (no shapes) — safe to pull into raw alongside its own shapes,
# since ontology-shapes-raw.ttl's RawPersonShape/RawOrganizationShape/etc.
# reference pulse:ExtractionOutput/pulse:partOfRun as sh:path/sh:class values.
PROVENANCE_VOCAB = [
    "ontology-definitions-provenance.ttl",
]

CANONICAL_FILES = SHARED_FILES + [
    "ontology-shapes-canonical.ttl",
]

RAW_FILES = SHARED_FILES + PROVENANCE_VOCAB + [
    "ontology-definitions-raw.ttl",
    "ontology-enumerations-raw.ttl",
    "ontology-shapes-raw.ttl",
]

PROVENANCE_FILES = SHARED_FILES + PROVENANCE_VOCAB + [
    "ontology-shapes-provenance.ttl",
]

VARIANTS = {
    "ontology-combined-canonical.ttl": CANONICAL_FILES,
    "ontology-combined-raw.ttl": RAW_FILES,
    "ontology-combined-provenance.ttl": PROVENANCE_FILES,
}


def platform_source_files(platform_name: str) -> list[str]:
    """Ordered source files for one platform under src/platforms/<name>/."""
    return [
        f"{platform_name}-definitions.ttl",
        f"{platform_name}-enumerations.ttl",
        f"{platform_name}-shapes.ttl",
    ]


def split_prefixes(text: str) -> tuple[list[tuple[str, str, str]], str]:
    """Split leading @prefix lines from the rest of the file.

    Returns a list of (name, uri, raw_line) triples and the remaining body text.
    """
    lines = text.splitlines()
    prefixes = []
    rest_start = 0
    for i, line in enumerate(lines):
        if line.startswith("@prefix"):
            match = PREFIX_RE.match(line)
            if not match:
                raise ValueError(f"Malformed @prefix line: {line!r}")
            prefixes.append((match.group(1), match.group(2), line))
            rest_start = i + 1
        elif line.strip() == "":
            continue
        else:
            break
    rest = "\n".join(lines[rest_start:]).strip("\n")
    return prefixes, rest


def combine(base_dir: Path, source_files: list[str]) -> str:
    # Dedupe by prefix name, not by exact line text — two files binding the
    # same name with different whitespace must not produce two @prefix lines
    # for it. Binding the same name to two different URIs is a real conflict
    # and fails the build rather than silently picking one.
    seen: dict[str, tuple[str, str]] = {}
    bodies: list[str] = []

    for name in source_files:
        text = (base_dir / name).read_text(encoding="utf-8")
        prefixes, body = split_prefixes(text)
        for prefix_name, uri, raw_line in prefixes:
            if prefix_name in seen and seen[prefix_name][0] != uri:
                raise ValueError(
                    f"Conflicting @prefix '{prefix_name}:' while combining {base_dir / name}: "
                    f"<{uri}> vs already-seen <{seen[prefix_name][0]}>."
                )
            if prefix_name not in seen:
                seen[prefix_name] = (uri, raw_line)
        if body:
            bodies.append(body)

    prefix_lines = [raw_line for _, raw_line in seen.values()]
    return "\n".join(prefix_lines) + "\n\n" + "\n\n".join(bodies) + "\n"


def discover_platforms(platforms_dir: Path) -> list[Path]:
    """Return sorted platform directories under src/platforms/."""
    if not platforms_dir.is_dir():
        return []
    return sorted(p for p in platforms_dir.iterdir() if p.is_dir() and not p.name.startswith("."))


def build_all(root: Path, *, check_only: bool = False) -> int:
    ontology_dir = root / ONTOLOGY_DIR
    platforms_dir = root / PLATFORMS_DIR
    drift: list[Path] = []

    for output_file, source_files in VARIANTS.items():
        combined = combine(ontology_dir, source_files)
        target = ontology_dir / output_file
        rel = ONTOLOGY_DIR / output_file
        if check_only:
            if not target.exists() or target.read_text(encoding="utf-8") != combined:
                drift.append(rel)
        else:
            target.write_text(combined, encoding="utf-8", newline="\n")
            print(f"Wrote {rel.as_posix()} from {len(source_files)} source files.")

    for platform_dir in discover_platforms(platforms_dir):
        name = platform_dir.name
        source_files = platform_source_files(name)
        missing = [f for f in source_files if not (platform_dir / f).is_file()]
        if missing:
            raise FileNotFoundError(
                f"Platform '{name}' under {PLATFORMS_DIR / name} is missing required files: {missing}"
            )
        combined = combine(platform_dir, source_files)
        output_file = f"{name}-combined.ttl"
        target = platform_dir / output_file
        rel = PLATFORMS_DIR / name / output_file
        if check_only:
            if not target.exists() or target.read_text(encoding="utf-8") != combined:
                drift.append(rel)
        else:
            target.write_text(combined, encoding="utf-8", newline="\n")
            print(f"Wrote {rel.as_posix()} from {len(source_files)} source files.")

    if check_only:
        if drift:
            print("Combined ontology files are out of date; run tools/python/build/combine_ontology.py:")
            for path in drift:
                print(f"  - {path.as_posix()}")
            return 1
        print("All combined ontology and platform files are up to date.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that all combined TTL files match their split sources without modifying disk.",
    )
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[3]
    return build_all(root, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main())
