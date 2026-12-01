"""Point the backend at a temp data folder (with its exports folder) and a
nonexistent env file, so tests never open the real database, statement files
or secrets, or write exports to the real folder. The folder is deleted when
the run ends."""

import atexit
import os
import shutil
import tempfile

_data_dir = tempfile.mkdtemp(prefix="balanceai-test-")
os.environ["BALANCEAI_DATA_DIR"] = _data_dir
os.environ["BALANCEAI_ENV_FILE"] = os.path.join(_data_dir, "nonexistent.env")
os.environ["BALANCEAI_EXPORTS_DIR"] = os.path.join(_data_dir, "exports")
atexit.register(shutil.rmtree, _data_dir, ignore_errors=True)
