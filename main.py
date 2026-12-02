#!/usr/bin/env python3
"""Korte starter: python main.py [--demo] [--port ...] [--obd-port ...]"""
import sys

from bmw.app import main

if __name__ == "__main__":
    sys.exit(main())
