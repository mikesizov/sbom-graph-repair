"""CLI regression tests for SBOM Graph Repair."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "sbom-graph-repair.py"
EXAMPLE = PROJECT / "examples" / "disconnected-bom.json"


class GraphRepairTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.bom = Path(self.directory.name) / "bom.json"
        self.bom.write_bytes(EXAMPLE.read_bytes())

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.bom), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def read_bom(self):
        return json.loads(self.bom.read_text(encoding="utf-8"))

    def write_bom(self, document):
        self.bom.write_text(json.dumps(document), encoding="utf-8")

    def test_dry_run_does_not_modify_file(self):
        before = self.bom.read_bytes()
        result = self.run_cli("--dry-run")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Linking 2 top-level nodes", result.stdout)
        self.assertEqual(self.bom.read_bytes(), before)

    def test_reconnect_and_preserve_project_dependencies(self):
        before = self.read_bom()
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        after = self.read_bom()
        self.assertEqual(after["dependencies"][0]["dependsOn"], ["project-a", "project-b"])
        self.assertEqual(after["dependencies"][1:], before["dependencies"][1:])
        self.assertEqual(after["components"], before["components"])
        self.assertEqual(after["metadata"], before["metadata"])

    def test_create_missing_root_entry(self):
        document = self.read_bom()
        document["dependencies"].pop(0)
        self.write_bom(document)
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertEqual(
            self.read_bom()["dependencies"][0],
            {"ref": "solution", "dependsOn": ["project-a", "project-b"]},
        )

    def test_preserve_existing_root_links(self):
        document = self.read_bom()
        document["dependencies"][0]["dependsOn"] = ["project-a"]
        self.write_bom(document)
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertEqual(
            self.read_bom()["dependencies"][0]["dependsOn"], ["project-a", "project-b"]
        )

    def test_idempotent_repair(self):
        self.assertEqual(self.run_cli().returncode, 0)
        before = self.bom.read_bytes()
        result = self.run_cli()
        self.assertEqual(result.returncode, 0)
        self.assertIn("nothing to change", result.stdout)
        self.assertEqual(self.bom.read_bytes(), before)

    def test_missing_file(self):
        self.bom.unlink()
        self.assertEqual(self.run_cli().returncode, 1)

    def test_invalid_json(self):
        self.bom.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli().returncode, 1)

    def test_missing_root_reference(self):
        document = self.read_bom()
        del document["metadata"]["component"]["bom-ref"]
        self.write_bom(document)
        self.assertEqual(self.run_cli().returncode, 1)

    def test_invalid_dependencies_structure(self):
        document = self.read_bom()
        document["dependencies"] = {}
        self.write_bom(document)
        self.assertEqual(self.run_cli().returncode, 1)


if __name__ == "__main__":
    unittest.main()
