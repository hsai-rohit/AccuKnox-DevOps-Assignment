#!/usr/bin/env bash
# Adapted from nyrahul/wisecow, Apache-2.0: persistent listener and HTTP framing.
set -euo pipefail

if [[ "${1:-}" == "--handle" ]]; then
    IFS= read -r request || exit 0
    while IFS= read -r header && [[ "$header" != $'\r' && -n "$header" ]]; do
        :
    done

    wisdom="$(fortune)"
    cow="$(cowsay "$wisdom")"
    body="<pre>${cow}</pre>"
    length="$(printf '%s' "$body" | wc -c)"
    printf 'HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %s\r\nConnection: close\r\n\r\n%s' "$length" "$body"
else
    echo 'Wisdom served on port=4499...'
    exec socat TCP-LISTEN:4499,reuseaddr,fork 'EXEC:/usr/local/bin/wisecow --handle'
fi
