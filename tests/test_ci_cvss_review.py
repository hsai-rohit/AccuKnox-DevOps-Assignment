import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ci-cvss-review.py"


class CvssReviewTests(unittest.TestCase):
    def run_review(self, finding, reviews=()):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs").mkdir()
            (root / "docs" / "ci-cvss-reviewed.json").write_text(json.dumps(list(reviews)))
            (root / "report.json").write_text(json.dumps({"Results": [{"Vulnerabilities": [finding]}]}))
            return subprocess.run([sys.executable, str(SCRIPT), "report.json"], cwd=root, capture_output=True, text=True)

    def test_low_score_passes(self):
        finding = {"VulnerabilityID": "CVE-test", "PkgName": "pkg", "InstalledVersion": "1", "CVSS": {"nvd": {"V3Score": 4.0}}}
        self.assertEqual(self.run_review(finding).returncode, 0)

    def test_high_or_missing_score_blocks_until_exact_review(self):
        finding = {"VulnerabilityID": "CVE-test", "PkgName": "pkg", "InstalledVersion": "1"}
        review = {"id": "CVE-test", "package": "pkg", "installed_version": "1", "review": "Documented vendor advisory"}
        self.assertEqual(self.run_review(finding).returncode, 1)
        self.assertEqual(self.run_review(finding, [review]).returncode, 0)
        finding["InstalledVersion"] = "2"
        self.assertEqual(self.run_review(finding, [review]).returncode, 1)
        finding["CVSS"] = {"nvd": {"V3Score": 9.8}}
        self.assertEqual(self.run_review(finding, [review]).returncode, 1)


if __name__ == "__main__":
    unittest.main()
