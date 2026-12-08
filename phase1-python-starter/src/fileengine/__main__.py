"""Allow ``python -m fileengine``."""

from fileengine.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
