#!/usr/bin/env python3
"""Atajo:  python run_cli.py   (equivale a python -m tlapalero.cli)"""
import sys
from tlapalero.cli.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
