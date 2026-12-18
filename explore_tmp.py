import urllib.request, os
UA={"User-Agent":"Mozilla/5.0 (bulgaria-in-numbers data bot)"}
os.makedirs("tmpx",exist_ok=True)
for i,u in enumerate(open("di_urls.txt").read().split("\n")):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90) as r: d=r.read()
    print(i,len(d)); open(f"tmpx/ft_{i}.bin","wb").write(d)
