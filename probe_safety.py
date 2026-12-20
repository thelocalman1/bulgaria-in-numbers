import sys, subprocess, urllib.request, urllib.parse, tempfile
sys.path.insert(0,"scripts")
from xlsx_read import read_workbook
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
def get(u):
    u=urllib.parse.quote(u,safe=":/%?=&")
    r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90); return r.read(), dict(r.headers)
b,h=get("https://www.mvr.bg/upload/315961/STAT_2025.xlsx")
print("XLSX",len(b),h.get("Last-Modified"))
for name,rows in read_workbook(b).items():
    print("=== SHEET",name,len(rows))
    for r in rows[:70]:
        cells=[str(c).strip() for c in r if c not in (None,"")]
        if cells: print("  |"," | ".join(cells)[:300])
b,h=get("https://www.mvr.bg/upload/349903/1БЮЛЕТИН_October.pdf")
print("PDF",len(b),h.get("Last-Modified"))
with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
    f.write(b); f.flush()
    t=subprocess.run(["pdftotext","-layout",f.name,"-"],capture_output=True,text=True).stdout
print(t[:12000])
