FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18

ENV PATH="/usr/games:${PATH}"

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        bash=5.2.21-2ubuntu4 \
        cowsay=3.03+dfsg2-8 \
        fortune-mod=1:1.99.1-7.3build1 \
        fortunes-min=1:1.99.1-7.3build1 \
        socat=1.8.0.0-4ubuntu0.1 \
    && rm -rf /var/lib/apt/lists/*

COPY --chmod=0755 app/wisecow.sh /usr/local/bin/wisecow
COPY --chmod=0644 wisecow-source/LICENSE /usr/share/doc/wisecow/LICENSE

USER 10001:10001
WORKDIR /tmp
EXPOSE 4499
CMD ["/usr/local/bin/wisecow"]
