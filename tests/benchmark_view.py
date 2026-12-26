"""Offline report viewer benchmark with 200 synthetic findings."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
data={"schema_version":1,"source":"Synthetic report","findings":[{"code":f"C{i}","category":"SEO","severity":["high","medium","low","pass"][i%4],"title":f"Rule {i}","count":i,"detail":f"Rule details {i}","recommendation":"Test recommendation"} for i in range(200)]}
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True,args=["--disable-background-networking","--disable-component-update","--no-first-run"])
    page=browser.new_page(viewport={"width":1280,"height":900},offline=True)
    page.route("http**/*",lambda route:route.abort())
    page.goto((root/"index.html").as_uri())
    page.locator("#import").set_input_files({"name":"synthetic.json","mimeType":"application/json","buffer":json.dumps(data).encode()})
    page.locator("#source").filter(has_text="Synthetic report").wait_for()
    result=page.evaluate("""() => {const q=document.getElementById('query'),list=document.getElementById('findings'); const times=[]; let mutations=0; const o=new MutationObserver(()=>{});o.observe(list,{childList:true});for(let run=0;run<7;run++){const t=performance.now();for(let i=0;i<30;i++){q.value=i%2?'Rule 1':'';q.dispatchEvent(new Event('input'));void list.offsetHeight;}times.push(performance.now()-t);mutations+=o.takeRecords().reduce((n,r)=>n+r.addedNodes.length+r.removedNodes.length,0);}o.disconnect();return {median_ms:times.sort((a,b)=>a-b)[3],node_add_remove:mutations,iterations:210};}""")
    print(json.dumps(result))
    browser.close()

