"""`python -m bot` runs the bot; `python -m bot selftest BK-48213` checks the booking-API connection."""
import sys

from pydantic import ValidationError

from .app import main

if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValidationError as exc:  # missing / malformed environment variables: explain, don't dump a traceback
        print("Configuration error - check your .env file:", file=sys.stderr)
        for err in exc.errors():
            print(f"  {'.'.join(str(p) for p in err['loc']).upper()}: {err['msg']}", file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        sys.exit(0)
