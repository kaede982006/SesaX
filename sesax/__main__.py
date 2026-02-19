from __future__ import annotations

import sys

from sesax.bot import run
from sesax.config import Config, ConfigError


def main() -> None:
    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    run(config)


if __name__ == "__main__":
    main()

