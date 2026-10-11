"""Make the repo root importable so tests can `import projects`, `import tracker`.

The app is a flat module layout with no package, so without this pytest cannot
resolve the imports when run from anywhere but the root.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
