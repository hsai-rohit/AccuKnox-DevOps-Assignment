# Wisecow assessment

The upstream application in `wisecow-source/` comes from [nyrahul/wisecow](https://github.com/nyrahul/wisecow) at commit `32b220c9deecb46d621f6c849599d838b39ad488` and is distributed under its [Apache-2.0 license](wisecow-source/LICENSE). The original source is unchanged. The image runs `app/wisecow.sh`, an adaptation that uses socat for a persistent listener and HTTP framing after the original listener disconnected one immediate request and did not stop before the Docker timeout. The supplied reference project informed the non-root, restricted build-context and socat design choices.

Build and run locally:

```sh
docker build -t wisecow:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:4499:4499 wisecow:local
```

In another terminal, run `curl --fail http://127.0.0.1:4499/`. Stop the container with Ctrl+C. Local testing verified repeated and concurrent responses, numeric UID/GID 10001, read-only root with writable temporary storage, and SIGTERM shutdown. On 2026-12-19, a prior Debian image had two critical and three high Scout findings and 53 high Trivy package findings. The current Ubuntu image passed the tested vendor-severity HIGH/CRITICAL filters but still has unresolved findings at other severities, including CVSS-high glibc issues. See the [security review](docs/security-review.md) for exact results and fix status. Active-request shutdown and package reproducibility remain unverified. This is a local assessment prototype; its minimal HTTP handler lacks request/header timeouts, method and path validation, and HTML escaping. Local TLS and the CI workflow are described below; persistent local Kubernetes CD is not implemented.

## Local Kubernetes

The manifests in `kubernetes/` were tested with a dedicated single-node Kind v0.33.0 cluster using Kubernetes v1.36.4. Two Pods became Ready, three in-cluster Service requests returned Wisecow, a deleted Pod was replaced, and a rolling restart completed with two new Ready Pods and three further successful Service requests. This confirms local behavior, not multi-node high availability. The cluster uses local images; it does not pull from a registry.

The commands below assume a Windows workspace with this repository in `AccuKnox-DevOps-Assignment/` and a sibling private `learning/` directory. Docker Desktop's Linux engine, `kubectl`, Python, Git for Windows OpenSSL and internet access are required. The kubeconfig and all generated keys and certificates must stay outside the repository. Check the active context and never run these commands against an unrelated cluster.

For a **new** project-specific cluster, from the workspace root in PowerShell, download the official Kind binary, verify its release SHA256, and create a separate kubeconfig:

```powershell
New-Item -ItemType Directory -Force ./learning/tools | Out-Null
curl.exe -fL -o ./learning/tools/kind-v0.33.0.exe https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-windows-amd64
if ((Get-FileHash ./learning/tools/kind-v0.33.0.exe -Algorithm SHA256).Hash -ne '4b22adaa135368c5a465d56bbd8e520cbea87272a06ca00b6078e7b81515c9fc') { throw 'Kind checksum mismatch' }
./learning/tools/kind-v0.33.0.exe create cluster --name wisecow-assessment --kubeconfig ./learning/wisecow-kind.kubeconfig --image kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed --wait 180s
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig config current-context
```

If that project cluster and kubeconfig already exist, reuse them instead of recreating or overwriting them. Confirm the context is `kind-wisecow-assessment`. Build and load the image, then create the namespace:

```powershell
docker build -t wisecow:phase7-ubuntu-20261219 ./AccuKnox-DevOps-Assignment
./learning/tools/kind-v0.33.0.exe load docker-image wisecow:phase7-ubuntu-20261219 --name wisecow-assessment
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -f ./AccuKnox-DevOps-Assignment/kubernetes/namespace.yaml
```

Next follow **Local HTTPS with Contour** below to install Contour and create the TLS Secret before applying the full manifests. The full kustomization includes an `HTTPProxy`, so it requires Contour's CRD. After those steps, check the deployment and access the Service:

```powershell
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow rollout status deployment/wisecow
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow get pods,service,endpointslices
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow port-forward service/wisecow 8080:80
```

While port-forwarding, open `http://127.0.0.1:8080/`; stop port-forwarding with Ctrl+C. Persistent local deployment is not implemented.

## Kubernetes security

The Deployment uses two non-root Pods, a read-only root filesystem, a bounded `/tmp`, dropped capabilities, RuntimeDefault seccomp, disabled ServiceAccount token automount, resource limits and HTTP readiness/liveness probes. On the local Kind cluster, both Pods were Ready and runtime checks confirmed their user, root mount, effective capabilities, seccomp filter, missing token and CPU/memory limits. A separate temporary Pod with deliberately failing probes became unready and was restarted; it was removed after the test.

`kubernetes/networkpolicy.yaml` permits ingress to Wisecow Pods on TCP port 4499 from Pods in the `wisecow` namespace labeled `access: wisecow-client`, and from the controller described below. In this Kind cluster, two temporary clients both reached both Wisecow Pods before the policy; afterward the labeled client reached both Pods and the Service, while the unlabeled client timed out. Policies are additive and enforcement depends on the cluster network plugin. Pod labels are not an authentication mechanism; anyone allowed to create suitably labeled Pods in that namespace may match the rule. Egress is not restricted. The policy also permits Envoy Pods labeled `app: envoy` in the `projectcontour` namespace to connect to port 4499. Kubernetes node-originated probes and port-forwarding should not be treated as proof of allowed or denied Pod traffic.

The test cluster has one node; multi-node availability and uninterrupted service during rollouts have not been proven. A Phase 7 new-image rollout was sampled as described below.

## Local HTTPS with Contour

[Contour v1.33.8](https://github.com/projectcontour/contour/releases/tag/v1.33.8) is tested upstream with Kubernetes 1.35–1.37. Its official example creates cluster-scoped CRDs and RBAC and runs Contour and Envoy in `projectcontour`; the local preparation below changes Envoy to a ClusterIP Service and removes host ports. The standard controller role can read Secrets cluster-wide, so use this example only in a trusted test cluster. The upstream example generates additional Contour–Envoy mTLS Secrets. Images in that example are version-tagged, not digest-pinned.

From the workspace root, with the dedicated Kind cluster running and `python`, `kubectl`, `curl.exe`, and Git for Windows OpenSSL installed, prepare and install once:

```powershell
curl.exe -fL -o ./learning/contour-v1.33.8.zip https://github.com/projectcontour/contour/archive/refs/tags/v1.33.8.zip
python ./AccuKnox-DevOps-Assignment/scripts/prepare-contour.py ./learning/contour-v1.33.8.zip ./learning/contour-v1.33.8
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -f ./learning/contour-v1.33.8
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour rollout status deployment/contour --timeout=240s
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour rollout status daemonset/envoy --timeout=240s
```

The preparation script refuses an existing output directory; use the existing prepared files on this machine rather than rerunning it. To generate fresh local credentials and deploy the route, run once:

```powershell
./AccuKnox-DevOps-Assignment/scripts/create-local-tls.ps1
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow create secret tls wisecow-tls --cert=./learning/wisecow-tls/wisecow.crt --key=./learning/wisecow-tls/wisecow.key
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -k ./AccuKnox-DevOps-Assignment/kubernetes
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow get httpproxy wisecow
```

The certificate generator refuses to overwrite an existing directory. The local CA and server certificate expire after 30 days; the test certificate generated on 2026-12-19 expires on **2027-01-18**. Check and renew them before use. Their private keys, certificates and kubeconfig remain in `learning/` and must not be committed. Existing materials need an intentional renewal process; the commands do not install a CA into Windows trust or alter the hosts file.

To verify, forward the controller Service on localhost:

```powershell
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour port-forward --address 127.0.0.1 service/envoy 18080:80 18443:443
```

In a second terminal run `python ./AccuKnox-DevOps-Assignment/scripts/verify-local-https.py --ca ./learning/wisecow-tls/ca.crt`. It verifies the CA and `wisecow.local` hostname while connecting to localhost. For redirect testing, run `curl.exe --noproxy '*' --resolve wisecow.local:18080:127.0.0.1 -H 'Host: wisecow.local' -I http://wisecow.local:18080/`. With the explicit Host header, the redirect points to the normal HTTPS port 443. Without it, Envoy preserves the incoming `:18080` port in the redirect. Neither destination maps automatically to the HTTPS port-forward at 18443, so use the explicit verifier instead of following this redirect locally. Stop port-forwarding with Ctrl+C. Windows curl using Schannel could not check revocation for this local CA on the test machine, so the final trust check used Python's OpenSSL-backed client rather than disabling certificate verification.

On the test cluster the HTTPProxy was valid; ten trusted HTTPS requests returned Wisecow with TLS 1.3, and HTTP returned 301 to `https://wisecow.local/`. Envoy access logs showed successful responses from both backend Pod IPs. An unlabeled temporary Pod timed out connecting to both backends after the policy update. A separate test forwarded HTTPS on localhost port 443 and verified the 301 destination with the CA; binding local port 80 was denied, so the HTTP request used port 18080 with an explicit Host header. These earlier checks did not demonstrate uninterrupted service or a new-image deployment; a later rollout test is described below.

## Python health checks

From the repository directory, create a virtual environment and install the pinned direct and transitive dependencies:

```powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -v
./.venv/Scripts/python.exe scripts/system_health.py --cpu-threshold 80 --memory-threshold 80 --disk-threshold 80 --max-processes 500 --disk-path / --log-file health.log
./.venv/Scripts/python.exe scripts/app_health.py https://example.com/ --timeout 5 --expected-status 200 --retries 2 --max-response-time 3
```

On Linux, use `.venv/bin/python` instead. The system monitor samples CPU over one second, reports memory and disk usage, and counts the process IDs visible to it, including sleeping processes. A container may see a limited PID namespace while psutil CPU and memory readings can reflect the host rather than cgroup limits; run it on the intended Linux host for host monitoring. Threshold alerts occur when a value exceeds its limit. Use a suitable disk path; `--log-file` appends results and is optional. Both programs return 0 for healthy, 1 for an alert or DOWN, and 2 for invalid arguments or a system-monitor collection/logging error.

The application checker measures elapsed time per request, follows redirects, expects HTTP 200 by default, and retries failed attempts when requested. `--timeout` sets Requests' connect/read timeout, not a guaranteed total deadline. Use `--ca-cert` to supply a CA file; certificate validation is never disabled. The target hostname must resolve to the endpoint. For the local Kind port-forward shown above, the following PowerShell example invokes the actual checker with a process-local DNS override; it leaves the hosts file and Windows trust unchanged:

```powershell
@'
import os, runpy, socket, sys
os.environ["NO_PROXY"] = "wisecow.local"
original = socket.getaddrinfo
def resolve(host, port, *args, **kwargs):
    return original("127.0.0.1" if host == "wisecow.local" else host, port, *args, **kwargs)
socket.getaddrinfo = resolve
sys.argv = ["scripts/app_health.py", "https://wisecow.local:18443/", "--ca-cert", "../learning/wisecow-tls/ca.crt"]
runpy.run_path("scripts/app_health.py", run_name="__main__")
'@ | ./.venv/Scripts/python.exe -
```

The original 15 health-check unit tests passed in Windows and Linux; the later 17-test suite, including CI review-gate tests, passed on Windows and GitHub Actions. The Linux system monitor returned healthy output with permissive thresholds, an alert with `--max-processes 0`, and an error for a missing disk path. The Linux application checker returned UP for the deployed Wisecow HTTPS endpoint with its CA and DOWN without that CA; the test used a process-local hostname override and did not modify system DNS or trust. The tests mock metric threshold and HTTP failure scenarios rather than stressing the machine.

## Phase 7 image and rollout verification

The project image uses Ubuntu 24.04 LTS with a digest-pinned base and pinned direct apt package versions. `cowsay`, `fortune-mod` and `fortunes-min` come from Ubuntu Universe; Canonical's standard Main security commitment does not automatically cover Universe packages in the same way. No Ubuntu Pro repository was used. Apt upgrades and transitive packages are not snapshot-pinned, and the local image tag is mutable: rebuilding it can produce a different image.

The image built on 2026-12-19 had Docker image ID `sha256:cb16e3815d85f0604b08f2dcbd09ad6848d661a2a1409748d1b81e473bcff54d` and scanned image config ID `sha256:9a341ba635a5d3fb8ca7d61a51a16986d32a9eb95f4c1994fbb0dad4ab979afa`. Its hardened container passed 20 sequential and 20 concurrent HTTP checks and SIGTERM shutdown. The exact image was loaded into Kind and both Ready Pods were correlated to that scanned config ID. Three authorized in-cluster Service requests and a separate CA-verified HTTPS request passed after the rollout.

During a 4.32-second rollout-status interval, 11 sampled HTTPS requests succeeded. The entire roughly 60-second, single-client observation recorded 177 successes and no failures; the largest gap between samples was about 0.80 seconds. This sample does not establish zero downtime or multi-node availability.

Trivy 0.77.0 with its 2026-12-19 vulnerability database returned no vendor-rated HIGH/CRITICAL findings on this image; Scout 1.28.0 also returned none with that filter. The unfiltered Trivy report still had 40 affected package/CVE entries across 24 CVEs (35 MEDIUM and 5 LOW). Ubuntu lists glibc `CVE-2026-146837` and `CVE-2026-146838` as vulnerable with medium vendor priority but high CVSS scores. No fix was reported in the saved scan. These are not suppressed or considered resolved.

Phase 8 adds a GitHub Actions workflow; the vendor-severity filters and separate CVSS review are described below. The broader CVSS-high risk remains unresolved. The untouched upstream script still has documented ShellCheck findings; the maintained application script passes.

## GitHub Actions CI and GHCR

`.github/workflows/ci.yml` validates pull requests without publishing. For pushes to `main`, it builds and tests one image, scans it with Trivy, preserves the all-severity JSON as a workflow artifact, and transfers the checked image to a separate publishing job. That job verifies the archive checksum and image ID, applies the CVSS review gate, and only then tags and pushes the same image as `ghcr.io/<owner>/<repository>:<full-commit-sha>`. GHCR access uses the workflow token; the publication job alone has `packages: write`. The separate disposable Kubernetes integration job is described below; it does not update a persistent cluster.

Docker Scout is optional and does not gate publishing. To enable its independent job on main pushes, set the repository Actions variable `ENABLE_DOCKER_SCOUT` to `true` and configure `DOCKERHUB_USER` and `DOCKERHUB_TOKEN` secrets for a Docker Hub account entitled to Scout; never commit credentials. Scout did not run successfully in the earlier GitHub Actions attempts because the runner lacked entitlement. Fork pull requests do not receive these secrets. GitHub repository or package settings can still prevent GHCR publication.

The Trivy vendor HIGH/CRITICAL gate fails closed, and the all-severity report is retained even if the Trivy gate fails. The additional CVSS check requires a documented exact CVE/package/version review for CVSS-high or missing-score entries. The exact findings reviewed from the Phase 7 and first CI scan are recorded in `docs/ci-cvss-reviewed.json`; they remain unresolved and are not suppressed scan results. A vendor-medium GnuTLS finding, CVE-2026-67693, also has CVSS 7.5 and Ubuntu lists Noble as needing evaluation. See [the security review](docs/security-review.md). New package versions require new review; changing the review file must not be used to hide risk. Workflow runs and image publication require actual GitHub verification.

## Disposable Kubernetes integration

After a trusted `main` run successfully publishes its image, the workflow creates an isolated Kind cluster on a GitHub-hosted runner. It pulls this repository's commit-tagged GHCR image and checks the published digest and image ID. It looks through earlier commits for a previously published image from the same repository; when found, it deploys that image first and rolls forward to the current image. With no earlier published ancestor, it deploys the current image and exercises a restart, which is not a test of a change between distinct images. The job verifies two Ready Pods, image identity, Service endpoints and response, and HTTPS using a fresh one-day CA and certificate with hostname verification. The job keeps credentials, kubeconfig and TLS files in a temporary directory, removes that directory at exit and attempts to delete the cluster; cluster deletion errors are ignored before the disposable runner ends.

This is **disposable integration deployment**, not persistent continuous deployment. A GitHub-hosted runner cannot directly reach a private laptop cluster without connectivity into the local network. A safer future design is a locally operated pull-based reconciler that verifies approved commit-specific image digests and accesses the API locally; it would need its own access control, credential handling, lifecycle and tests. No public Kubernetes API or public-repository self-hosted runner is installed by this workflow. The ephemeral Kind cluster is single-node and its default networking does not establish that NetworkPolicy restrictions are enforced. Contour's test installation retains the cluster-wide Secret-read permission documented above.

The [assessment readiness review](docs/assessment-readiness.md) maps both problem statements to the evidence, outstanding risks and the limits of persistent local deployment.
