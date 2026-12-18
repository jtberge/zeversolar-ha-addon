"""CLI entrypoint for the Zeversolar RS485 monitor."""

import argparse
import logging
import sys

from .config import load_config
from .monitor import Monitor


def _setup_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root.addHandler(handler)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Zeversolar RS485 Monitor")
    parser.add_argument("--options", default="/data/options.json")
    parser.add_argument("--state", default="/data/state.json")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config(args.options, state_path=args.state)
    _setup_logging(cfg.log_level)

    monitor = Monitor(cfg)
    monitor.run()


if __name__ == "__main__":
    main()
