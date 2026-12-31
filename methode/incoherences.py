# Former name, kept so that projects set up before keep working.
import runpy, sys
from pathlib import Path
if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("inconsistencies.py")), run_name="__main__")
else:
    sys.modules[__name__] = __import__("inconsistencies")
