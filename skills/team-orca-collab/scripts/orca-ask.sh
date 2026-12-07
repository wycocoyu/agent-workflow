#!/usr/bin/env python3
"""Backward-compatible wrapper forwarding to agent-ask.sh."""
import os
import runpy
import sys

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
TARGET = os.path.join(SCRIPT_DIR, "agent-ask.sh")
sys.argv[0] = TARGET
runpy.run_path(TARGET, run_name="__main__")
