# Former place of method/inconsistencies.py, kept so that projects set up before keep working.
import importlib, runpy, sys
from pathlib import Path
CIBLE = Path(__file__).resolve().parent.parent / "method" / "inconsistencies.py"
if __name__ == "__main__":
    sys.path[0] = str(CIBLE.parent)
    runpy.run_path(str(CIBLE), run_name="__main__")
else:
    sys.path.insert(0, str(CIBLE.parent))
    del sys.modules[__name__]
    sys.modules[__name__] = importlib.import_module(CIBLE.stem)
