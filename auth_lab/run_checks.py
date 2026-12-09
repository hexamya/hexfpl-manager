"""Run offline checks in fresh subprocesses; stop on the first failure."""
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
CHECKS=[
    ("refresh_probe.py","mock"),
    ("session_manager.py",),
    ("persistent_session.py","mock"),
    ("fpl_client.py",),
    ("lineup.py",),
    ("lineup_save.py",),
    ("transfer_plan.py",),
    ("transfer_save.py",),
    ("chip_save.py",),
    ("web_server.py","--mock"),
    ("test_integration.py",),
    ("telegram_auth.py",),
    ("test_telegram.py",),
]
for script,*args in CHECKS:
    print("\n==>",script,*args,flush=True)
    subprocess.run([sys.executable,str(ROOT/"auth_lab"/script),*args],cwd=ROOT,check=True)
print("\nPASS: all offline regression checks",flush=True)
