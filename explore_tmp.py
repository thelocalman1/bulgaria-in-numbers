import subprocess, sys
r = subprocess.run([sys.executable, "scripts/fetch_public_finances.py"], capture_output=True, text=True)
open("tmpx/report.txt", "w").write(f"rc={r.returncode}\n{r.stdout}\n{r.stderr}")
