#!/usr/bin/env python3
"""Open a new terminal or agent in Orca (shortcut wrapper for agent-spawn.sh --backend orca)."""
import os
import runpy
import sys

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
TARGET = os.path.join(SCRIPT_DIR, "agent-spawn.sh")
sys.argv = [os.path.join(SCRIPT_DIR, "orca-spawn.sh"), "--backend", "orca", *sys.argv[1:]]
runpy.run_path(TARGET, run_name="__main__")
