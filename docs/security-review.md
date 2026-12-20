# Image security notes

The image uses Ubuntu 24.04 LTS. Scan results change as packages and vulnerability databases change; a passing gate does not mean the image is vulnerability-free.

## Findings recorded on 2026-12-19

Trivy 0.77.0 reported **40 affected package/CVE entries across 24 CVEs**: 35 medium and 5 low. The vendor-severity HIGH/CRITICAL filter passed for the tested Ubuntu image, and the saved report did not list fixes for those entries. In `libc6` and `libc-bin` 2.39-0ubuntu8.13, Ubuntu rated [CVE-2026-146837](https://ubuntu.com/security/CVE-2026-146837) and [CVE-2026-146838](https://ubuntu.com/security/CVE-2026-146838) medium, while their CVSS scores were 7.0 and 7.4 (high). Ubuntu also rated [CVE-2026-67693](https://ubuntu.com/security/CVE-2026-67693) medium while its CVSS score was 7.5; Noble needed evaluation. These findings remain visible and are not fixed or suppressed by review.

`cowsay`, `fortune-mod` and `fortunes-min` come from Ubuntu Universe, whose security maintenance differs from Main. The base is digest-pinned and direct packages are version-pinned, but apt upgrades and transitive packages are not snapshot-pinned. Rebuilds can differ and pins need maintenance.

An earlier Debian image had two critical and three high Scout findings and 53 high Trivy package entries. It was replaced by the Ubuntu image; those older findings are not findings for the current image. Local Scout testing of the Ubuntu candidate reported zero HIGH/CRITICAL, but Scout did not pass in the earlier GitHub Actions attempts because the runner lacked entitlement.

## CI scan policy

- Trivy scans vulnerabilities and secrets, saves an all-severity JSON artifact, and blocks publication for vendor-rated HIGH/CRITICAL findings.
- A separate check requires a recorded review for each high-CVSS or missing-score CVE, package and installed version. See [ci-cvss-reviewed.json](ci-cvss-reviewed.json). A review does not remove or fix a finding; new versions or unreviewed findings require review.
- Docker Scout is optional and does not block publication. It requires an entitled Docker Hub account when enabled.

Check vendor advisories and repeat scans before later releases. The original upstream script still has documented ShellCheck warnings; the maintained adapted script passes.
