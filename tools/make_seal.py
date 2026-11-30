#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write seal.json (SHA-256 of the Quran data, the letter pictures and the fonts) next to the plugin.
   python3 tools/make_seal.py [plugin dir]      (build_ipk.sh runs it before every build)"""
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    HERE, "..", "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions", "SaadQuranHub")
base = os.path.abspath(base)
spec = importlib.util.spec_from_file_location("guard", os.path.join(base, "guard.py"))
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
seal = guard.seal_make(base)
old = None
try:
    old = json.load(open(os.path.join(base, "seal.json")))
except Exception:
    pass
if old and old.get("files") == seal["files"]:
    print("seal unchanged (%d files)" % len(seal["files"]))
else:
    json.dump(seal, open(os.path.join(base, "seal.json"), "w"), indent=0, sort_keys=True)
    print("seal written: %d files" % len(seal["files"]))
