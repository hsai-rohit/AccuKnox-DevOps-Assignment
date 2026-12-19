# Wisecow assessment

The upstream application in `wisecow-source/` comes from [nyrahul/wisecow](https://github.com/nyrahul/wisecow) at commit `32b220c9deecb46d621f6c849599d838b39ad488` and is distributed under its [Apache-2.0 license](wisecow-source/LICENSE). The original source is unchanged. The image runs `app/wisecow.sh`, an adaptation that uses socat for a persistent listener and HTTP framing after the original listener disconnected one immediate request and did not stop before the Docker timeout. The supplied reference project informed the non-root, restricted build-context and socat design choices.

Build and run locally:

```sh
docker build -t wisecow:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:4499:4499 wisecow:local
```

In another terminal, run `curl --fail http://127.0.0.1:4499/`. Stop the container with Ctrl+C. Local testing verified repeated and concurrent responses, numeric UID/GID 10001, read-only root with writable temporary storage, and SIGTERM shutdown. On 2026-12-19, Docker Scout v1.28.0 reported two critical and three high findings in Perl and SQLite, with no fixed versions reported. Trivy scanning, active-request shutdown and package reproducibility remain unverified. This is a local assessment prototype; its minimal HTTP handler lacks request/header timeouts, method and path validation, and HTML escaping. Local TLS is described below; CI/CD is not yet implemented.

## Local Kubernetes

The manifests in `kubernetes/` were tested with a dedicated single-node Kind v0.33.0 cluster using Kubernetes v1.36.4. Two Pods became Ready, three in-cluster Service requests returned Wisecow, a deleted Pod was replaced, and a rolling restart completed with two new Ready Pods and three further successful Service requests. This confirms local behavior, not multi-node high availability. The cluster uses local images; it does not pull from a registry.

From the workspace root, with Docker Desktop running and the project-specific Kind binary and kubeconfig already present:

```powershell
docker build -t wisecow:local ./AccuKnox-DevOps-Assignment
./learning/tools/kind-v0.33.0.exe load docker-image wisecow:local --name wisecow-assessment
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment apply -k ./AccuKnox-DevOps-Assignment/kubernetes
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow rollout status deployment/wisecow
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow get pods,service,endpointslices
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n wisecow port-forward service/wisecow 8080:80
```

While port-forwarding, open `http://127.0.0.1:8080/`; stop port-forwarding with Ctrl+C. The kubeconfig contains cluster credentials and must remain private. The local Kind cluster and project tools are outside this repository; these commands assume they were already created and do not install them. Persistent deployment is not yet verified.

## Kubernetes security

The Deployment uses two non-root Pods, a read-only root filesystem, a bounded `/tmp`, dropped capabilities, RuntimeDefault seccomp, disabled ServiceAccount token automount, resource limits and HTTP readiness/liveness probes. On the local Kind cluster, both Pods were Ready and runtime checks confirmed their user, root mount, effective capabilities, seccomp filter, missing token and CPU/memory limits. A separate temporary Pod with deliberately failing probes became unready and was restarted; it was removed after the test.

`kubernetes/networkpolicy.yaml` permits ingress to Wisecow Pods on TCP port 4499 from Pods in the `wisecow` namespace labeled `access: wisecow-client`, and from the controller described below. In this Kind cluster, two temporary clients both reached both Wisecow Pods before the policy; afterward the labeled client reached both Pods and the Service, while the unlabeled client timed out. Policies are additive and enforcement depends on the cluster network plugin. Pod labels are not an authentication mechanism; anyone allowed to create suitably labeled Pods in that namespace may match the rule. Egress is not restricted. The policy also permits Envoy Pods labeled `app: envoy` in the `projectcontour` namespace to connect to port 4499. Kubernetes node-originated probes and port-forwarding should not be treated as proof of allowed or denied Pod traffic.

The test cluster has one node; neither multi-node availability nor uninterrupted service during rollouts has been proven. The Phase 3 rolling restart reused the existing image and did not test a new-image rollout.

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

The certificate generator refuses to overwrite an existing directory. The local CA and server certificate expire after 30 days; their private keys, certificates and kubeconfig remain in `learning/` and must not be committed. Existing materials need an intentional renewal process; the commands do not install a CA into Windows trust or alter the hosts file.

To verify, forward the controller Service on localhost:

```powershell
kubectl --kubeconfig ./learning/wisecow-kind.kubeconfig --context kind-wisecow-assessment -n projectcontour port-forward --address 127.0.0.1 service/envoy 18080:80 18443:443
```

In a second terminal run `python ./AccuKnox-DevOps-Assignment/scripts/verify-local-https.py --ca ./learning/wisecow-tls/ca.crt`. It verifies the CA and `wisecow.local` hostname while connecting to localhost. For redirect testing, run `curl.exe --noproxy '*' --resolve wisecow.local:18080:127.0.0.1 -H 'Host: wisecow.local' -I http://wisecow.local:18080/`. With the explicit Host header, the redirect points to the normal HTTPS port 443. Without it, Envoy preserves the incoming `:18080` port in the redirect. Neither destination maps automatically to the HTTPS port-forward at 18443, so use the explicit verifier instead of following this redirect locally. Stop port-forwarding with Ctrl+C. Windows curl using Schannel could not check revocation for this local CA on the test machine, so the final trust check used Python's OpenSSL-backed client rather than disabling certificate verification.

On the test cluster the HTTPProxy was valid; ten trusted HTTPS requests returned Wisecow with TLS 1.3, and HTTP returned 301 to `https://wisecow.local/`. Envoy access logs showed successful responses from both backend Pod IPs. An unlabeled temporary Pod timed out connecting to both backends after the policy update. A separate test forwarded HTTPS on localhost port 443 and verified the 301 destination with the CA; binding local port 80 was denied, so the HTTP request used port 18080 with an explicit Host header. These checks do not demonstrate uninterrupted service during rollout or a new-image deployment.
