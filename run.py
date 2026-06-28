#!/usr/bin/env python3
"""Run PrintHost straight from the source tree:  python run.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from printhost.application import main

if __name__ == "__main__":
    sys.exit(main(sys.argv))
