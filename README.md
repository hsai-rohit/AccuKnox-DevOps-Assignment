# Wisecow assessment

The upstream application in `wisecow-source/` comes from [nyrahul/wisecow](https://github.com/nyrahul/wisecow) at commit `32b220c9deecb46d621f6c849599d838b39ad488` and is distributed under its [Apache-2.0 license](wisecow-source/LICENSE). The original source is unchanged. The image runs `app/wisecow.sh`, an adaptation that uses socat for a persistent listener and HTTP framing after the original listener disconnected one immediate request and did not stop before the Docker timeout. The supplied reference project informed the non-root, restricted build-context and socat design choices.

Build and run locally:

```sh
docker build -t wisecow:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:4499:4499 wisecow:local
```

In another terminal, run `curl --fail http://127.0.0.1:4499/`. Stop the container with Ctrl+C. Local testing verified repeated and concurrent responses, numeric UID/GID 10001, read-only root with writable temporary storage, and SIGTERM shutdown. On 2026-12-19, Docker Scout v1.28.0 reported two critical and three high findings in Perl and SQLite, with no fixed versions reported. Trivy scanning, active-request shutdown and package reproducibility remain unverified. This is a local assessment prototype; its minimal HTTP handler lacks request/header timeouts, method and path validation, and HTML escaping. Kubernetes, TLS and CI/CD are not yet implemented.
