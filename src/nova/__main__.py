"""Entry point: python -m nova"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nova", description="Nova — Hey Nova Windows voice assistant")
    parser.add_argument("--settings", action="store_true", help="Open Settings on launch")
    parser.add_argument("--enroll", action="store_true", help="Run the voice enrollment wizard")
    args = parser.parse_args(argv)
    from nova.app import NovaApplication

    app = NovaApplication(sys.argv if argv is None else ["nova", *argv])
    if args.enroll:
        app.open_enrollment()
    if args.settings:
        app.open_settings()
    return app.start()


if __name__ == "__main__":
    raise SystemExit(main())
