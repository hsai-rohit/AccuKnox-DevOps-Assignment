"""Extract the pinned Contour examples and adapt them for local port-forwarding."""

import argparse
import zipfile
from pathlib import Path

FILES = (
    "00-common.yaml", "01-contour-config.yaml", "01-crds.yaml",
    "02-job-certgen.yaml", "02-rbac.yaml", "02-role-contour.yaml",
    "02-service-contour.yaml", "02-service-envoy.yaml", "03-contour.yaml",
    "03-envoy.yaml",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    prefix = "contour-1.33.8/examples/contour/"
    with zipfile.ZipFile(args.archive) as archive:
        for name in FILES:
            content = archive.read(prefix + name).decode("utf-8")
            if name == "02-service-envoy.yaml":
                if content.count("  externalTrafficPolicy: Local\n") != 1 or content.count("  type: LoadBalancer\n") != 1:
                    raise ValueError("Unexpected Envoy Service manifest")
                start = content.index("  annotations:\n")
                end = content.index("spec:\n", start)
                content = content[:start] + content[end:]
                content = content.replace("  externalTrafficPolicy: Local\n", "")
                content = content.replace("  type: LoadBalancer\n", "  type: ClusterIP\n")
            if name == "03-envoy.yaml":
                for line in ("          hostPort: 80\n", "          hostPort: 443\n"):
                    if content.count(line) != 1:
                        raise ValueError("Unexpected Envoy DaemonSet manifest")
                    content = content.replace(line, "")
            (args.output / name).write_text(content, encoding="utf-8", newline="\n")
    print(f"Prepared Contour manifests in {args.output}")


if __name__ == "__main__":
    main()
