import subprocess, sys, urllib.request
r = subprocess.run([sys.executable, "scripts/fetch_electricity.py"], capture_output=True, text=True)
out = f"rc={r.returncode}\n{r.stdout}\n{r.stderr}\n"
try:
    b = urllib.request.urlopen(urllib.request.Request("https://files.ember-energy.org/public-downloads/price/outputs/european_wholesale_electricity_price_data_monthly.csv", headers={"User-Agent":"bulgaria-in-numbers/1.0"}), timeout=60).read()
    out += b[:600].decode() + "\n" + "\n".join(l for l in b.decode().splitlines() if "Bulgaria" in l)[-800:]
except Exception as e:
    out += f"ember raw fail {e}"
open("tmpx/report.txt", "w").write(out)
