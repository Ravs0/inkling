"""Double-click to start Inkling (runs without a console window)."""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)

# Without a console, pythonw has nowhere to write errors, and anything that
# tries fails silently (this stopped the keyboard hook from starting). Send
# them to a file instead.
if sys.stderr is None or sys.stdout is None:
    data = os.path.join(os.environ.get("APPDATA", here), "Inkling")
    os.makedirs(data, exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(data, "errors.log"), "a", encoding="utf-8", buffering=1)

if "--self-test" in sys.argv:  # used by the build to check a packaged copy; opens no window
    from inkling.selftest import run  # noqa: E402
    sys.exit(run(os.path.join(os.environ.get("APPDATA", here), "Inkling", "self-test.log")))

from inkling.app import main  # noqa: E402

main()
