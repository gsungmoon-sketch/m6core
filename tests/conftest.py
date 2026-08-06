"""pytest conftest — make the repository root importable so that
`import m6core.core.units` works regardless of where pytest is invoked.

The repository is laid out as:

    <repo-root>/
        m6core/     (the package)
        tests/      (this directory)

so the repo root is one level above this file's directory.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
