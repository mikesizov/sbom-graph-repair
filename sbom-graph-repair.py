#!/usr/bin/env python3
"""
SBOM Graph Repair: reconnect missing root dependency links in CycloneDX JSON SBOMs.

Usage:
    sbom-graph-repair.py [bom.json] [--dry-run]

Return codes:
    0 - successful execution
    1 - invalid input document
    2 - unexpected execution failure
"""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


LOG_LIMIT = 20


class InvalidDocument(Exception):
    pass


class DependencyGraph:
    def __init__(self, document):
        self.document = document
        self.root = self._resolve_root()
        self.entries = document.setdefault("dependencies", [])
        self.nodes = self._collect_nodes()

    def _resolve_root(self):
        metadata = self.document.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}

        component = metadata.get("component")
        component = component if isinstance(component, dict) else {}

        reference = component.get("bom-ref")

        if not isinstance(reference, str) or not reference:
            raise InvalidDocument(
                "No metadata.component.bom-ref, nothing to link to "
                "(check the generation step)"
            )

        return reference

    def _collect_nodes(self):
        if not isinstance(self.entries, list):
            raise InvalidDocument("'dependencies' is not a list")

        nodes = []

        for entry in self.entries:
            if not isinstance(entry, dict):
                continue

            reference = entry.get("ref")

            if not isinstance(reference, str) or not reference:
                continue

            if not isinstance(entry.get("dependsOn", []), list):
                entry["dependsOn"] = []

            nodes.append(entry)

        rejected = len(self.entries) - len(nodes)

        if rejected:
            print(
                f"Warning: skipped {rejected} malformed dependency entries"
            )

        return nodes

    def _find_subtree_roots(self):
        candidates = {node["ref"] for node in self.nodes}

        for node in self.nodes:
            candidates.difference_update(
                reference
                for reference in node.get("dependsOn", [])
                if isinstance(reference, str)
            )

        candidates.discard(self.root)

        return candidates

    def _root_node(self):
        for node in self.nodes:
            if node["ref"] == self.root:
                return node

        node = {
            "ref": self.root,
            "dependsOn": [],
        }

        self.entries.insert(0, node)

        return node

    def reconnect(self):
        subtree_roots = self._find_subtree_roots()
        root_node = self._root_node()

        existing = {
            reference
            for reference in root_node.get("dependsOn", [])
            if isinstance(reference, str)
        }

        missing = sorted(subtree_roots.difference(existing))

        existing.update(subtree_roots)
        existing.discard(self.root)

        root_node["dependsOn"] = sorted(existing)

        return missing, len(existing)


def read_document(path):
    if not path.is_file():
        raise InvalidDocument(f"BOM file not found: {path}")

    try:
        document = json.loads(path.read_text(encoding="utf-8"))

    except json.JSONDecodeError as error:
        raise InvalidDocument(
            f"BOM is not valid JSON: {error}"
        ) from error

    except (OSError, UnicodeDecodeError) as error:
        raise InvalidDocument(
            f"Could not read BOM: {error}"
        ) from error

    if not isinstance(document, dict):
        raise InvalidDocument(
            "BOM top level is not a JSON object"
        )

    return document


def save_document(path, document):
    temporary_path = None

    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".bom-",
            suffix=".tmp",
            dir=path.absolute().parent,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)

            json.dump(
                document,
                stream,
                indent=2,
                ensure_ascii=False,
            )

            stream.flush()
            os.fsync(stream.fileno())

        temporary_path.replace(path)

    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def parse_arguments():
    cli = argparse.ArgumentParser(
        description="SBOM Graph Repair: reconnect top-level dependency subtrees."
    )

    cli.add_argument(
        "path",
        nargs="?",
        default="bom.json",
        type=Path,
        help="path to the CycloneDX JSON BOM",
    )

    cli.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change without writing",
    )

    return cli.parse_args()


def report_changes(root, references):
    print(
        f"Linking {len(references)} top-level nodes to root {root}:"
    )

    for reference in references[:LOG_LIMIT]:
        print(f"  + {reference}")

    remaining = len(references) - LOG_LIMIT

    if remaining > 0:
        print(f"  ... and {remaining} more")


def execute(options):
    document = read_document(options.path)
    graph = DependencyGraph(document)

    added, total = graph.reconnect()

    if not added:
        print(
            f"Root {graph.root} is already linked to every "
            f"top-level node ({total} in dependsOn), nothing to change"
        )
        return 0

    report_changes(graph.root, added)

    if options.dry_run:
        print("Dry run: BOM not modified")
        return 0

    save_document(options.path, document)

    print(f"Root {graph.root} now dependsOn {total} nodes")

    return 0


def main():
    try:
        return execute(parse_arguments())

    except InvalidDocument as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    except Exception as error:
        print(
            f"Unexpected error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
