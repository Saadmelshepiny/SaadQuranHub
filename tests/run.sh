#!/bin/sh
# Run every test:  sh tests/run.sh      (SQH_EXT=<Extensions folder> tests another copy of the plugin)
cd "$(dirname "$0")"
fail=0
for t in test_quiz test_align test_ffmpeg_sync test_31 test_32 test_33 test_34 test_package; do
  if [ "$t" = "test_ffmpeg_sync" ] && ! command -v ffmpeg >/dev/null; then echo "$t: skipped (no ffmpeg)"; continue; fi
  out=$(python3 -u $t.py 2>&1); rc=$?
  echo "$out" | grep -E "FAIL|tests:" | tail -5
  if [ $rc -ne 0 ] || echo "$out" | grep -q "FAIL:" || ! echo "$out" | grep -q "tests:"; then echo "   ^^^ $t FAILED"; echo "$out" | tail -15; fail=1; fi
done
exit $fail
