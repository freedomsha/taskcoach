"""Lance le même audit que Task Coach avec un second relevé si nécessaire."""
from pathlib import Path
import runpy
import sys


def main():
    if not sys.platform.startswith("linux"):
        raise SystemExit("Ce diagnostic nécessite Linux")
    launcher = Path(__file__).resolve().parents[1] / "taskcoach.py"
    sys.path.insert(0, str(launcher.parent))
    sys.argv[0] = str(launcher)
    result = runpy.run_path(str(launcher), run_name="__main__",
                            init_globals={"_diagnostic_linux": True})
    return result.get("_audit_status", 3)


if __name__ == "__main__":
    raise SystemExit(main())
