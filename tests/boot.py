# -*- coding: utf-8 -*-
"""Common start of every test: enigma2 stand-ins + the plugin imported as P.
The plugin under test: $SQH_EXT (an Extensions folder) or src/ of this repository."""
import os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stubs; stubs.install()
EXT = os.environ.get("SQH_EXT") or os.path.join(HERE, "..", "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions")
EXT = os.path.abspath(EXT)
PLUGDIR = os.path.join(EXT, "SaadQuranHub")
ext = types.ModuleType("Plugins.Extensions"); ext.__path__ = [EXT]
if os.environ.get("SQH_EXTRA_EXT"):              # e.g. a folder holding SaadCore (test_34)
    ext.__path__.append(os.environ["SQH_EXTRA_EXT"])
sys.modules["Plugins.Extensions"] = ext; sys.modules["Plugins"].Extensions = ext
from Plugins.Extensions.SaadQuranHub import plugin as P
