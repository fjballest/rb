#
# headless test: python3 tests/test_util.py
# util/ is the same in RoadBook and DayJournal (see util/README.md): its
# files are those of util/SUMS, and those of the other app's clone when it
# is next to this one.
#
import os
import subprocess
import sys

top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
r = subprocess.run(["sh", os.path.join(top, "util", "check")], capture_output=True, text=True)
print(r.stderr, end="")
print("ok util/ the same as its SUMS and the other app's" if r.returncode == 0 else "FAIL util/ differs")
print("ALL OK" if r.returncode == 0 else "FAILED")
sys.exit(r.returncode)
