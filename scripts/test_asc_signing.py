#!/usr/bin/env python3
"""Offline test: the keychain check must find the installer identity under Apple's keychain name,
or every upload creates another Mac Installer certificate (Apple caps them). Run: python3 scripts/test_asc_signing.py"""
import subprocess, sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import asc_signing as a

def fake(out):
    return lambda *args, **kw: types.SimpleNamespace(stdout=out, returncode=0)

real = subprocess.run
try:
    subprocess.run = fake('  1) AAA "Apple Distribution: X (T)"\n  2) BBB "3rd Party Mac Developer Installer: X (T)"\n')
    assert a.keychain_has("Apple Distribution")
    assert a.keychain_has("Mac Installer Distribution"), "installer identity under its keychain name not found"
    subprocess.run = fake('  1) AAA "Apple Distribution: X (T)"\n')
    assert not a.keychain_has("Mac Installer Distribution")
finally:
    subprocess.run = real
print("asc_signing keychain check: ok")
