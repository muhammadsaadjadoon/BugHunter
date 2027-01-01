"""Tests use their own empty storage folder, never the real one."""

import os
import tempfile

os.environ["BUGHUNTER_STORAGE"] = tempfile.mkdtemp(prefix="bughunter-test-")
