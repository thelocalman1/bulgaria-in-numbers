import subprocess, sys
r = subprocess.run([sys.executable, "scripts/fetch_electricity.py"], capture_output=True, text=True)
open("tmpx/report.txt", "w").write(f"rc={r.returncode}\n{r.stdout}\n{r.stderr}\n")
