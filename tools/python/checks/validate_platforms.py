"""Validate every platform ontology under src/platforms/<name>/ against shacl-shacl.ttl."""

from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import sys

import rdflib
from pyshacl import validate

SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
_SHAPES_GRAPH: rdflib.Graph | None = None


def _init_worker(shacl_shacl_path: str) -> None:
    global _SHAPES_GRAPH
    graph = rdflib.Graph()
    graph.parse(shacl_shacl_path, format="turtle")
    _SHAPES_GRAPH = graph


def _validate_one(platform_dir_str: str) -> tuple[str, bool, str]:
    platform_dir = Path(platform_dir_str)
    name = platform_dir.name
    required = [
        f"{name}-definitions.ttl",
        f"{name}-enumerations.ttl",
        f"{name}-shapes.ttl",
        f"{name}-combined.ttl",
    ]
    missing = [f for f in required if not (platform_dir / f).is_file()]
    if missing:
        return (
            name,
            False,
            f"FAIL {name}: missing files {missing}",
        )

    try:
        for fname in required[:-1]:
            part_graph = rdflib.Graph()
            part_graph.parse(platform_dir / fname, format="turtle")

        combined_path = platform_dir / f"{name}-combined.ttl"
        data_graph = rdflib.Graph()
        data_graph.parse(combined_path, format="turtle")
    except Exception as exc:
        return (
            name,
            False,
            f"FAIL {name}: RDF parse error: {exc}",
        )

    assert _SHAPES_GRAPH is not None
    conforms, results_graph, results_text = validate(
        data_graph=data_graph,
        shacl_graph=_SHAPES_GRAPH,
        debug=False,
    )
    warnings = list(results_graph.subjects(SH.resultSeverity, SH.Warning))
    if conforms and not warnings:
        return (
            name,
            True,
            f"PASS {name:30s} ({len(data_graph):5d} triples)",
        )
    return (
        name,
        False,
        f"FAIL {name:30s} (conforms={conforms}, warnings={len(warnings)})\n{results_text}",
    )


def main() -> int:
    project_root = Path(__file__).resolve().parents[3]
    platforms_dir = project_root / "src" / "platforms"
    shacl_shacl_file = project_root / "src" / "quality-checks" / "shacl-shacl.ttl"

    if not platforms_dir.is_dir():
        print(f"No platforms directory found at {platforms_dir}")
        return 1

    platform_dirs = sorted(
        p for p in platforms_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
    )
    if not platform_dirs:
        print(f"No platform folders found under {platforms_dir}")
        return 1

    workers = min(len(platform_dirs), max(1, min(8, os.cpu_count() or 1)))
    passed = 0
    failed = 0
    failures: list[str] = []

    if workers == 1:
        _init_worker(str(shacl_shacl_file))
        results = [_validate_one(str(p)) for p in platform_dirs]
    else:
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_worker,
            initargs=(str(shacl_shacl_file),),
        ) as pool:
            results = list(pool.map(_validate_one, [str(p) for p in platform_dirs]))

    for name, ok, message in results:
        print(message)
        if ok:
            passed += 1
        else:
            failed += 1
            failures.append(name)

    print("=" * 70)
    print(f"Platforms validated: {passed + failed} | Passed: {passed} | Failed: {failed}")
    if failures:
        for item in failures:
            print(f"  - {item}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
