FROM debian:trixie-20261123-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

ENV PATH="/usr/games:${PATH}"

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        bash cowsay fortune-mod fortunes-min socat \
    && rm -rf /var/lib/apt/lists/*

COPY --chmod=0755 app/wisecow.sh /usr/local/bin/wisecow
COPY --chmod=0644 wisecow-source/LICENSE /usr/share/doc/wisecow/LICENSE

USER 10001:10001
WORKDIR /tmp
EXPOSE 4499
CMD ["/usr/local/bin/wisecow"]
