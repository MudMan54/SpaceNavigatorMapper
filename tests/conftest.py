import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# v108.203: the Mapper keeps its files in Documents\SpaceNavigator Mapper; the tests never touch the
# real Documents folder.
import os  # noqa: E402
import tempfile  # noqa: E402

os.environ.setdefault(
    "SPNAV_DOCUMENTS_DIR", os.path.join(tempfile.mkdtemp(prefix="spnav_docs_"), "Documents")
)
