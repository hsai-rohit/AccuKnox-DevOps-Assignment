"""Verify the local port-forward using a CA file and the expected DNS name."""

import argparse
import http.client
import socket
import ssl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ca", required=True, help="Path to the local CA certificate")
    parser.add_argument("--port", type=int, default=18443)
    args = parser.parse_args()
    context = ssl.create_default_context(cafile=args.ca)
    with socket.create_connection(("127.0.0.1", args.port), timeout=10) as raw:
        with context.wrap_socket(raw, server_hostname="wisecow.local") as conn:
            conn.sendall(b"GET / HTTP/1.1\r\nHost: wisecow.local\r\nConnection: close\r\n\r\n")
            response = http.client.HTTPResponse(conn)
            response.begin()
            body = response.read()
            if response.status != 200 or b"<pre>" not in body or b"(__)" not in body:
                raise SystemExit("HTTPS response did not contain Wisecow output")
            print(f"Trusted HTTPS: {response.status}; hostname: wisecow.local; TLS: {conn.version()}")


if __name__ == "__main__":
    main()
