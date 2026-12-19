#!/usr/bin/env python3
"""Report system resource usage and alert when thresholds are exceeded."""

import argparse
import logging
import math
import sys

import psutil


def percentage(value):
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "must be a number from 0 to 100"
        ) from exc
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise argparse.ArgumentTypeError("must be a number from 0 to 100")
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


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu-threshold", type=percentage, default=80.0)
    parser.add_argument("--memory-threshold", type=percentage, default=80.0)
    parser.add_argument("--disk-threshold", type=percentage, default=80.0)
    parser.add_argument("--max-processes", type=non_negative_int, default=500)
    parser.add_argument(
        "--disk-path", default="/", help="Filesystem path to monitor"
    )
    parser.add_argument("--log-file", help="Append results to this file")
    return parser.parse_args(argv)


def collect_metrics(disk_path):
    return {
        "CPU": psutil.cpu_percent(interval=1),
        "Memory": psutil.virtual_memory().percent,
        "Disk": psutil.disk_usage(disk_path).percent,
        "Processes": len(psutil.pids()),
    }


def main(argv=None):
    args = parse_args(argv)
    try:
        metrics = collect_metrics(args.disk_path)
        limits = {"CPU": args.cpu_threshold, "Memory": args.memory_threshold,
                  "Disk": args.disk_threshold, "Processes": args.max_processes}
        lines = []
        for name, value in metrics.items():
            unit = "" if name == "Processes" else "%"
            level = "ALERT" if value > limits[name] else "OK"
            lines.append(
                f"{level} {name}: {value}{unit} (limit {limits[name]}{unit})"
            )
        if args.log_file:
            logger = logging.getLogger("system_health")
            handler = logging.FileHandler(args.log_file, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            try:
                for line in lines:
                    logger.info(line)
            finally:
                logger.removeHandler(handler)
                handler.close()
        print("\n".join(lines))
        return int(any(metrics[name] > limits[name] for name in metrics))
    except (OSError, psutil.Error) as exc:
        print(
            f"ERROR: unable to collect or log system health: {exc}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
