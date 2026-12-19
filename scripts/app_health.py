#!/usr/bin/env python3
"""Check an HTTP(S) application and report whether it is up or down."""

import argparse
import math
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests


def positive_float(value):
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive number") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return number


def non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "must be a non-negative integer"
        ) from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def http_status(value):
    number = non_negative_int(value)
    if not 100 <= number <= 599:
        raise argparse.ArgumentTypeError(
            "must be an HTTP status from 100 to 599"
        )
    return number


def url(value):
    try:
        parts = urlsplit(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname
                or parts.username or parts.password):
            raise ValueError("expected an HTTP(S) URL without credentials")
        _ = parts.port
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expected a valid HTTP(S) URL without credentials"
        ) from exc
    return value


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", type=url, help="HTTP or HTTPS endpoint")
    parser.add_argument(
        "--timeout", type=positive_float, default=5.0,
        help="Seconds per attempt",
    )
    parser.add_argument("--expected-status", type=http_status, default=200)
    parser.add_argument(
        "--max-response-time", type=positive_float,
        help="Maximum seconds per attempt",
    )
    parser.add_argument(
        "--retries", type=non_negative_int, default=0,
        help="Additional attempts",
    )
    parser.add_argument(
        "--ca-cert", type=Path, help="CA certificate for HTTPS verification"
    )
    args = parser.parse_args(argv)
    if args.ca_cert and not args.ca_cert.is_file():
        parser.error("--ca-cert must be an existing file")
    return args


def check(url_value, timeout, expected_status, max_response_time,
          retries, ca_cert):
    verify = str(ca_cert) if ca_cert else True
    for attempt in range(retries + 1):
        try:
            start = time.monotonic()
            response = requests.get(url_value, timeout=timeout, verify=verify)
            elapsed = time.monotonic() - start
            status = response.status_code
            response.close()
            if status != expected_status:
                message = f"HTTP {status}; expected {expected_status}"
            elif max_response_time is not None and elapsed > max_response_time:
                message = (
                    f"response took {elapsed:.3f}s; "
                    f"limit {max_response_time:.3f}s"
                )
            else:
                return True, (
                    f"HTTP {status} in {elapsed:.3f}s "
                    f"(attempt {attempt + 1})"
                )
        except requests.exceptions.SSLError as exc:
            message = f"TLS certificate error: {exc}"
        except requests.exceptions.Timeout as exc:
            message = f"timeout: {exc}"
        except requests.exceptions.ConnectionError as exc:
            message = f"connection error: {exc}"
        except (requests.exceptions.RequestException, OSError) as exc:
            message = f"request error: {exc}"
    return False, f"{message} (after {retries + 1} attempt(s))"


def main(argv=None):
    args = parse_args(argv)
    up, message = check(args.url, args.timeout, args.expected_status,
                        args.max_response_time, args.retries, args.ca_cert)
    print(f"{'UP' if up else 'DOWN'}: {message}")
    return 0 if up else 1


if __name__ == "__main__":
    sys.exit(main())
