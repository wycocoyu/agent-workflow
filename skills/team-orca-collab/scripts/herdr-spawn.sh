#!/usr/bin/env python3
"""Open a new terminal or agent in Herdr (shortcut wrapper for agent-spawn.sh --backend herdr)."""
import os
import runpy
import sys

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
TARGET = os.path.join(SCRIPT_DIR, "agent-spawn.sh")
sys.argv = [os.path.join(SCRIPT_DIR, "herdr-spawn.sh"), "--backend", "herdr", *sys.argv[1:]]
runpy.run_path(TARGET, run_name="__main__")
