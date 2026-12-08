import os
import subprocess
try:
    pid = int(open("dashboard.lock").read().strip())
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        print("dashboard (pid", pid, ") arrete")
    except Exception:
        print("taskkill indisponible ici, pid", pid)
except Exception:
    print("dashboard non lance")
try:
    os.remove("dashboard.lock")
except OSError:
    pass
