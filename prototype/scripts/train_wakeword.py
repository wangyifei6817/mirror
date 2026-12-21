"""Run openWakeWord's trainer with the fork start method on macOS.

The default 'spawn' method cannot pickle the trainer's lambda transforms;
fork avoids that serialization entirely.
"""
import multiprocessing as mp
import os
import runpy
from pathlib import Path

# config.yaml paths are relative to the repository root.
os.chdir(Path(__file__).resolve().parent.parent.parent)
mp.set_start_method("fork", force=True)
runpy.run_module("openwakeword.train", run_name="__main__")
