# Wisecow assessment

The upstream application in `wisecow-source/` comes from [nyrahul/wisecow](https://github.com/nyrahul/wisecow) at commit `32b220c9deecb46d621f6c849599d838b39ad488` and is distributed under its [Apache-2.0 license](wisecow-source/LICENSE). The original source is unchanged. The image runs `app/wisecow.sh`, an adaptation that uses socat for a persistent listener and HTTP framing after the original listener disconnected one immediate request and did not stop before the Docker timeout. The supplied reference project informed the non-root, restricted build-context and socat design choices.

Build and run locally:

```sh
docker build -t wisecow:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:4499:4499 wisecow:local
```

In another terminal, run `curl --fail http://127.0.0.1:4499/`. Stop the container with Ctrl+C. Local testing verified repeated and concurrent responses, numeric UID/GID 10001, read-only root with writable temporary storage, and SIGTERM shutdown. On 2026-12-19, Docker Scout v1.28.0 reported two critical and three high findings in Perl and SQLite, with no fixed versions reported. Trivy scanning, active-request shutdown and package reproducibility remain unverified. This is a local assessment prototype; its minimal HTTP handler lacks request/header timeouts, method and path validation, and HTML escaping. TLS and CI/CD are not yet implemented.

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

While port-forwarding, open `http://127.0.0.1:8080/`; stop port-forwarding with Ctrl+C. The kubeconfig contains cluster credentials and must remain private. The local Kind cluster and project tools are outside this repository; these commands assume they were already created and do not install them. TLS and persistent deployment are not yet verified.

## Kubernetes security

The Deployment uses two non-root Pods, a read-only root filesystem, a bounded `/tmp`, dropped capabilities, RuntimeDefault seccomp, disabled ServiceAccount token automount, resource limits and HTTP readiness/liveness probes. On the local Kind cluster, both Pods were Ready and runtime checks confirmed their user, root mount, effective capabilities, seccomp filter, missing token and CPU/memory limits. A separate temporary Pod with deliberately failing probes became unready and was restarted; it was removed after the test.

`kubernetes/networkpolicy.yaml` limits ingress to the Wisecow Pods on TCP port 4499 to Pods in the `wisecow` namespace labeled `access: wisecow-client`. In this Kind cluster, two temporary clients both reached both Wisecow Pods before the policy; afterward the labeled client reached both Pods and the Service, while the unlabeled client timed out. Policies are additive and enforcement depends on the cluster network plugin. Pod labels are not an authentication mechanism; anyone allowed to create suitably labeled Pods in that namespace may match the rule. Egress is not restricted. An ingress controller in another namespace will need an explicit reviewed allow rule before it can reach Wisecow. Kubernetes node-originated probes and port-forwarding should not be treated as proof of allowed or denied Pod traffic.

The test cluster has one node; neither multi-node availability nor uninterrupted service during rollouts has been proven. The Phase 3 rolling restart reused the existing image and did not test a new-image rollout.
