#!/usr/bin/env python3
"""Unit tests for the EPLAN job validator, generator, and verifier."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import eplan_job


def baseline_spec() -> dict:
    return {
        "schema_version": "1.0",
        "job": {
            "name": "unit-test",
            "target_project": r"C:\Projects\EPLAN\Unit-Test-Copy.elk",
            "eplan_version": "2022",
            "variant": "Electric P8",
        },
        "drawing": {"grid_mm": 1.0},
        "safety": {
            "project_copy_confirmed": True,
            "require_exclusive": True,
        },
        "pages": [
            {
                "id": "power",
                "type": "Circuit",
                "plant": "P1",
                "location": "L1",
                "counter": 1,
            }
        ],
        "operations": [
            {
                "id": "m1",
                "type": "function",
                "page": "power",
                "symbol_library": "IEC_symbol",
                "symbol": "M3",
                "variant": 0,
                "name": "=P1+L1-M1",
                "position": {"x": 100.0, "y": 100.0},
            },
            {
                "id": "w1",
                "type": "connection_line",
                "page": "power",
                "points": [
                    {"x": 100.0, "y": 100.0},
                    {"x": 120.0, "y": 100.0},
                    {"x": 120.0, "y": 80.0},
                ],
            },
        ],
    }


class ValidatorTests(unittest.TestCase):
    def validate(self, spec: dict) -> list[str]:
        return eplan_job.SpecValidator(spec, Path("unit.json")).validate()

    def test_baseline_is_valid(self) -> None:
        self.assertEqual(self.validate(baseline_spec()), [])

    def test_safety_confirmation_is_required(self) -> None:
        spec = baseline_spec()
        spec["safety"]["project_copy_confirmed"] = False
        self.assertTrue(any("must be true before generation" in error for error in self.validate(spec)))

    def test_unknown_raw_code_field_is_rejected(self) -> None:
        spec = baseline_spec()
        spec["operations"][0]["csharp"] = "System.IO.File.Delete(\"x\");"
        self.assertTrue(any("csharp: unknown field" in error for error in self.validate(spec)))

    def test_relative_project_diagonal_and_off_grid_are_rejected(self) -> None:
        spec = baseline_spec()
        spec["job"]["target_project"] = "Unit-Test.elk"
        spec["operations"][1]["points"][1] = {"x": 120.5, "y": 90.0}
        errors = self.validate(spec)
        self.assertTrue(any("absolute Windows path" in error for error in errors))
        self.assertTrue(any("align to drawing.grid_mm" in error for error in errors))
        self.assertTrue(any("diagonal segment" in error for error in errors))

    def test_undeclared_page_reference_is_rejected(self) -> None:
        spec = baseline_spec()
        spec["operations"][0]["page"] = "missing"
        self.assertTrue(any("references an undeclared page" in error for error in self.validate(spec)))


class GeneratorAndVerifierTests(unittest.TestCase):
    def test_generation_records_source_hash_and_normalizes_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(baseline_spec()), encoding="utf-8")
            output = root / "job"
            manifest = eplan_job.generate_job(baseline_spec(), spec_path, output, False)
            source = Path(manifest["files"]["source"]).read_bytes()
            self.assertEqual(manifest["artifacts"]["source_sha256"], hashlib.sha256(source).hexdigest())
            self.assertTrue(manifest["safety"]["project_copy_confirmed"])
            normalized = json.loads(Path(manifest["files"]["normalized_spec"]).read_text(encoding="utf-8"))
            self.assertEqual(normalized["operations"][0]["visible_name"], "=P1+L1-M1")
            self.assertIn("DynamicConnectionLine", source.decode("utf-8"))

    def test_verifier_accepts_exact_status_and_rejects_stale_token(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(baseline_spec()), encoding="utf-8")
            manifest = eplan_job.generate_job(baseline_spec(), spec_path, root / "job", False)
            manifest_path = Path(manifest["files"]["manifest"])
            status_path = Path(manifest["files"]["status"])
            status = {
                "status": "success",
                "execution_token": manifest["verification"]["execution_token_must_equal"],
                "action_name": manifest["action"]["name"],
                "project": manifest["target"]["project"],
                "created": manifest["expected"],
            }
            status_path.write_text(json.dumps(status), encoding="utf-8")
            result, exit_code = eplan_job.verify_manifest(manifest_path)
            self.assertEqual(exit_code, 0)
            self.assertEqual(result["status"], "verified")

            status["execution_token"] = "stale-token"
            status_path.write_text(json.dumps(status), encoding="utf-8")
            result, exit_code = eplan_job.verify_manifest(manifest_path)
            self.assertEqual(exit_code, 1)
            self.assertIn("execution token does not match manifest", result["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
