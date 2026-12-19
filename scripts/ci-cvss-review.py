import json
import sys
from pathlib import Path


def main():
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    reviews = json.loads(Path("docs/ci-cvss-reviewed.json").read_text(encoding="utf-8"))
    reviewed = {(r["id"], r["package"], r["installed_version"]) for r in reviews if r.get("review")}
    blocked = []
    for result in report.get("Results", []):
        for finding in result.get("Vulnerabilities", []):
            key = (finding["VulnerabilityID"], finding["PkgName"], finding["InstalledVersion"])
            scores = [score[k] for score in (finding.get("CVSS") or {}).values() for k in ("V2Score", "V3Score") if isinstance(score.get(k), (int, float)) and score[k] > 0]
            needs_review = not scores or any(score >= 7 for score in scores) or key[0] in {"CVE-2026-146837", "CVE-2026-146838"}
            if needs_review:
                status = "reviewed" if key in reviewed else "REVIEW REQUIRED"
                print(f"{status}: {' '.join(key)}")
                if key not in reviewed:
                    blocked.append(key)
    if blocked:
        print(f"Publication blocked: {len(blocked)} findings need review; missing CVSS data is not proof of low risk.")
        return 1
    print("All findings requiring CVSS review have a matching documented review. The underlying findings remain in the scan report.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
