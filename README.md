# SBOM Graph Repair

![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB)
![CycloneDX JSON](https://img.shields.io/badge/SBOM-CycloneDX_JSON-16a34a)
![Dependencies](https://img.shields.io/badge/Dependencies-None-64748b)

A lightweight, dependency-free utility for repairing disconnected dependency graphs in CycloneDX JSON SBOMs.

Designed for Software Composition Analysis (SCA) workflows where multi-project applications produce valid component inventories but incomplete root dependency relationships.

## The problem

When generating SBOMs for multi-project applications, tools such as cdxgen may produce separate dependency subgraphs without linking them to the root BOM component, regardless of the programming language or technology stack.

The components and their individual dependency relationships can still be present in the document. However, the disconnected subtrees may not be reachable from the BOM root, resulting in an incomplete dependency graph in Dependency-Track.

**SBOM Graph Repair** reconnects these top-level subtrees to the BOM root without modifying the component inventory or existing relationships between individual projects and packages.

![Disconnected dependency subtrees before repair and reconnected graph after repair](assets/dependency-graph.png)

## Features

- Detects declared dependency nodes with no incoming dependency references.
- Restores missing links to the BOM root.
- Preserves existing root links and project-to-package relationships.
- Creates the root dependency entry when necessary.
- Supports dry-run execution and CI/CD-friendly exit codes.
- Avoids rewriting unchanged BOM files.
- Replaces modified BOM files atomically.
- Requires only the Python standard library.

## Requirements

- Python 3.8 or later.
- A CycloneDX SBOM in JSON format.
- Write access to the BOM directory when applying changes.

No package installation is required.

## Quick start

Run these commands from the repository root.

Preview the links that would be added:

```bash
python3 sbom-graph-repair.py bom.json --dry-run
```

Repair the BOM in place:

```bash
python3 sbom-graph-repair.py bom.json
```

If no path is specified, the utility uses `bom.json` in the current working directory.

### CLI arguments

| Argument | Description |
| --- | --- |
| `path` | Path to the CycloneDX JSON SBOM. Defaults to `bom.json`. |
| `--dry-run` | Print planned changes without modifying the file. |
| `-h`, `--help` | Display command-line help. |

## How it works

The repair operates on the dependency topology in the SBOM.

1. Read the BOM root from `metadata.component.bom-ref`.
2. Collect declared dependency references from `dependencies[].ref`.
3. Exclude all nodes that appear in a `dependsOn` list, as well as the BOM root itself.
4. Identify the remaining nodes as candidate top-level subtree roots.
5. Merge their references into the BOM root's `dependsOn` list, preserving existing links.
6. If new links were added, write the updated document to a temporary file in the same directory and atomically replace the original.

### Example

Given a BOM containing the following dependency relationships:

```json
[
  {"ref": "solution", "dependsOn": []},
  {"ref": "project-a", "dependsOn": ["package-x"]},
  {"ref": "project-b", "dependsOn": ["package-y"]},
  {"ref": "package-x", "dependsOn": []},
  {"ref": "package-y", "dependsOn": []}
]
```

The root entry becomes:

```json
{
  "ref": "solution",
  "dependsOn": ["project-a", "project-b"]
}
```

All other dependency entries remain unchanged.

Try the included example without modifying the original fixture:

```bash
cp examples/disconnected-bom.json bom.json
python3 sbom-graph-repair.py bom.json --dry-run
python3 sbom-graph-repair.py bom.json
```

Expected repair output:

```text
Linking 2 top-level nodes to root solution:
  + project-a
  + project-b
Root solution now dependsOn 2 nodes
```

## CI/CD integration

Run SBOM Graph Repair after generating the SBOM with cdxgen and before uploading it to Dependency-Track. If the BOM is signed, run the repair before signing.

![SBOM generation, graph post-processing, and Dependency-Track ingestion](assets/pipeline-integration.png)

### Azure DevOps

Add the following step after SBOM generation. This example assumes that the utility and generated BOM are in the pipeline's working directory.

```yaml
- bash: |
    set -euo pipefail
    python3 sbom-graph-repair.py bom.json
  displayName: "Repair CycloneDX dependency graph"
```

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Repair completed, dry run completed, or no new links were needed. |
| 1 | Missing, unreadable, invalid, or unsupported BOM input. |
| 2 | Unexpected processing or write error. |

## Repository structure

```text
sbom-graph-repair/
├── sbom-graph-repair.py
├── README.md
├── .gitignore
├── assets/
│   ├── dependency-graph.png
│   └── pipeline-integration.png
├── examples/
│   └── disconnected-bom.json
└── tests/
    └── test_graph_repair.py
```

| Path | Purpose |
| --- | --- |
| `sbom-graph-repair.py` | Standalone graph repair utility. |
| `assets/` | Illustrations used in this documentation. |
| `examples/` | Sample CycloneDX BOM with disconnected project subtrees. |
| `tests/` | Automated CLI regression tests. |

## Running tests

```bash
python3 -m unittest discover -s tests -v
```

The test suite covers graph repair, preservation of existing dependencies, missing root entries, idempotency, dry-run behavior, and invalid input handling.

## Scope and limitations

SBOM Graph Repair is a graph-topology repair utility, not a CycloneDX schema validator or a source-code dependency analyzer.

- The heuristic assumes that unreferenced declared dependency nodes should be linked to the BOM root. It does not independently establish whether they are actual direct application dependencies. Review the dry-run output if this assumption is uncertain.
- Isolated cyclic subgraphs with no zero-incoming-edge node are not repaired.
- Components without corresponding dependency entries are not discovered as top-level nodes.
- Malformed entries are skipped; invalid dependency lists on otherwise valid entries are normalized in memory. Normalization alone does not trigger a write.
- No component or vulnerability records are generated, removed, or verified.
- Atomic replacement prevents partially written output, but can change the original file's permissions. It does not provide synchronization for concurrent writers.
- Modifying a signed SBOM may invalidate its signature.

For reliable results, use this tool as a post-processing step on generated SBOMs whose top-level project relationships are known to be incomplete.
