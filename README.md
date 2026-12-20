# Wisecow on Kubernetes

This project packages [Wisecow](https://github.com/nyrahul/wisecow), deploys it to Kubernetes with HTTPS, and includes two Python health-check scripts for the AccuKnox DevOps Trainee assessment.

The original source is preserved in `wisecow-source/`. The image uses `app/wisecow.sh`, an adaptation that adds a persistent listener and HTTP response framing after the original listener disconnected a repeated request and did not stop within the Docker timeout. The original project is available under the [Apache-2.0 license](wisecow-source/LICENSE).

## Project highlights

- Build a non-root Wisecow container and deploy two replicas behind a Kubernetes Service.
- Access the app over HTTPS using a locally generated certificate and Contour.
- Check Linux system health and an application's HTTP or HTTPS status with Python.
- Test, scan and publish a commit-tagged image to GHCR with GitHub Actions; test deployment in a temporary Kind cluster.

```text
GitHub push to main -> build + tests + scan -> GHCR image
                                              |
                                      temporary Kind cluster
                                      -> HTTPS -> Service -> Wisecow
```

## What's in the repository?

| Path | Purpose |
| --- | --- |
| `app/`, `Dockerfile` | Adapted application and container image |
| `kubernetes/` | Namespace, Deployment, Service, NetworkPolicy and HTTPS route |
| `scripts/` | Health checks and local/CI setup helpers |
| `tests/` | Python unit tests |
| `.github/workflows/` | CI, image publishing and temporary cluster test |
| `docs/` | [Security notes](docs/security-review.md) and the CI review data |
| `wisecow-source/` | Original source, attribution and license |

## Prerequisites

- Docker with its Linux engine running, Python 3, and internet access.
- For the local Kubernetes example: `kubectl`, [Kind](https://kind.sigs.k8s.io/docs/user/quick-start/), PowerShell, `curl.exe`, and Git for Windows OpenSSL.
- Use a dedicated test cluster. The examples use a private sibling `learning/` folder for the kubeconfig, tools and TLS files; never commit those files.

## Run with Docker

From the repository directory:

```sh
docker build -t wisecow:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:4499:4499 wisecow:local
```

Open `http://127.0.0.1:4499/` or run `curl --fail http://127.0.0.1:4499/` in another terminal. You should see a cow and a message. Stop the container with Ctrl+C.

## Run on Kubernetes with HTTPS

These PowerShell examples use a workspace containing this repository as `AccuKnox-DevOps-Assignment/` and a sibling `learning/` directory. Run them **from the workspace root**. The setup uses the previously tested local Kind and Contour versions; the complete fresh setup sequence was not rerun during the documentation cleanup. If the dedicated cluster or generated TLS files already exist, reuse them instead of recreating or overwriting them.

1. For a new cluster, download Kind, verify its checksum, and create a separate kubeconfig:

```powershell
New-Item -ItemType Directory -Force ./learning/tools | Out-Null
curl.exe -fL -o ./learning/tools/kind-v0.33.0.exe https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-windows-amd64
if ((Get-FileHash ./learning/tools/kind-v0.33.0.exe -Algorithm SHA256).Hash -ne '4b22adaa135368c5a465d56bbd8e520cbea87272a06ca00b6078e7b81515c9fc') { throw 'Kind checksum mismatch' }
./learning/tools/kind-v0.33.0.exe create cluster --name wisecow-assessment --kubeconfig ./learning/wisecow-kind.kubeconfig --image kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed --wait 180s
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig config current-context
```

Confirm the context is `kind-wisecow-assessment` before continuing.

2. Build and load the image and create the namespace:

```powershell
docker build -t wisecow:phase7-ubuntu-20261219 ./AccuKnox-DevOps-Assignment
./learning/tools/kind-v0.33.0.exe load docker-image wisecow:phase7-ubuntu-20261219 --name wisecow-assessment
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -f ./AccuKnox-DevOps-Assignment/kubernetes/namespace.yaml
```

3. Install Contour for HTTPS. `prepare-contour.py` adapts the upstream example for local port-forwarding and refuses to overwrite an existing output directory:

```powershell
curl.exe -fL -o ./learning/contour-v1.33.8.zip https://github.com/projectcontour/contour/archive/refs/tags/v1.33.8.zip
python ./AccuKnox-DevOps-Assignment/scripts/prepare-contour.py ./learning/contour-v1.33.8.zip ./learning/contour-v1.33.8
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -f ./learning/contour-v1.33.8
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour rollout status deployment/contour --timeout=240s
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour rollout status daemonset/envoy --timeout=240s
```

4. Generate a local CA and server certificate, create the Secret, and deploy Wisecow. `create-local-tls.ps1` keeps the files outside Git and refuses to overwrite them. The full manifest needs Contour's CRD, so install Contour first.

```powershell
./AccuKnox-DevOps-Assignment/scripts/create-local-tls.ps1
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow create secret tls wisecow-tls --cert=./learning/wisecow-tls/wisecow.crt --key=./learning/wisecow-tls/wisecow.key
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -k ./AccuKnox-DevOps-Assignment/kubernetes
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow rollout status deployment/wisecow
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow get pods,service,endpointslices
```

Expect two Ready Pods and two Service endpoints.

5. Forward HTTPS to your machine:

```powershell
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour port-forward --address 127.0.0.1 service/envoy 18443:443
```

In another terminal, verify the CA, hostname and response:

```powershell
python ./AccuKnox-DevOps-Assignment/scripts/verify-local-https.py --ca ./learning/wisecow-tls/ca.crt
```

A successful check reports `Trusted HTTPS: 200` for `wisecow.local`. Stop port-forwarding with Ctrl+C. The CA is not installed into Windows trust and the hosts file is not changed.

## Python health checks

From the repository directory, install dependencies and run tests:

On Linux:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

On Windows PowerShell, use `./.venv/Scripts/python.exe` in place of `.venv/bin/python` after creating the environment. These environment-setup commands were not rerun with a new `.venv` during this documentation cleanup; the existing test environment was used.

On Linux, check system metrics and a web endpoint (the exact example thresholds were not rerun during this cleanup):

```sh
.venv/bin/python scripts/system_health.py --cpu-threshold 80 --memory-threshold 80 --disk-threshold 80 --max-processes 500 --disk-path / --log-file health.log
.venv/bin/python scripts/app_health.py https://example.com/ --timeout 5 --expected-status 200 --retries 2
```

The first command prints metrics and alerts and optionally writes a log. The second prints `UP` or `DOWN`; use `--ca-cert path/to/ca.crt` for an HTTPS endpoint signed by your own CA. The app checker needs the URL's hostname to resolve and measures response status and time, not long-term uptime. Exit codes are `0` for healthy, `1` for an alert or DOWN, and `2` for invalid arguments or a system-monitor error. Container metrics can differ from host metrics.

## GitHub Actions and GHCR

Pull requests run checks without publishing. A push to `main` builds and tests one image, saves an all-severity Trivy report, checks the security gate, and publishes the tested image as `ghcr.io/<owner>/<repository>:<commit-sha>`. The workflow then deploys it to a temporary GitHub-hosted Kind cluster and checks the rollout, Service and trusted HTTPS. Docker Scout is optional and is not a publishing gate. See [security notes](docs/security-review.md) for the scan policy and findings.

## Notes and limitations

- Automated Kubernetes deployment is a **temporary CI integration test**. Persistent local CD is not implemented.
- The local cluster has one node. The Contour example can read Secrets cluster-wide; use it only in a trusted test cluster. NetworkPolicy enforcement depends on the cluster network plugin.
- Local certificates are valid for 30 days. The existing test certificate expires on **2027-01-18** and needs renewal; generated certificates and keys stay private.
- The Ubuntu image has unresolved findings, including two glibc CVEs rated medium by Ubuntu but high by CVSS. Universe package maintenance differs from Ubuntu Main. See the security notes before updating or publishing an image.
- The assessment asks for both a private repository and public access; clarify this with the assessor before submission.
