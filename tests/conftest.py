import os
import sys

# Let tests import app.py, storage.py, ... from the project folder.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
