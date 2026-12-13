import os
import sys

# Let tests import the app modules (auth, matching, ...) from the repo root.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
