'''
conftest.py

Pytest loads this automatically before collecting any tests under backend/.
The project's modules live in scattered Manager/Transformer/Resource folders
and import each other by bare name (e.g. "from KeyRecord import KeyRecord"),
so every module directory must be on sys.path for the test suites to run.
This makes a plain `pytest backend/` work locally and in CI with no manual
PYTHONPATH setup.
'''
import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))

_MODULE_DIRS = [
    "Security/Manager",
    "Security/Transformer",
    "Security/Resource",
    "Database",
    "DataManagement",
    "DataManagement/Manager",
    "DataManagement/Transformer",
    "DataManagement/Resource",
    "UserManagement",
]

for _relative in _MODULE_DIRS:
    _path = os.path.join(_BACKEND_DIR, _relative)
    if _path not in sys.path:
        sys.path.insert(0, _path)
