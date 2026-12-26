"use strict";
const $=id=>document.getElementById(id);
const labels={high:"要修正",medium:"要確認",low:"改善候補",pass:"検出なし"};
const captions={high:"優先して対応",medium:"内容を確認",low:"余裕があれば改善",pass:"問題の検出なし"};
const cats=["SEO","アクセシビリティ","リンク","パフォーマンス"];
const order=["high","medium","low","pass"];
const catLabels={"SEO":"検索対策","アクセシビリティ":"利用しやすさ","リンク":"リンク","パフォーマンス":"表示性能"};
let current,rows=[];
function valid(r){
 if(!r||r.schema_version!==1||typeof r.source!=="string"||r.source.length>3000||!Array.isArray(r.findings)||r.findings.length>200)throw new Error("対応していないレポート形式です。");
 for(const f of r.findings){if(!f||!order.includes(f.severity)||!cats.includes(f.category)||!Number.isSafeInteger(f.count)||f.count<0||!["code","title","detail","recommendation"].every(k=>typeof f[k]==="string"&&f[k].length<5000))throw new Error("診断項目の形式が不正です。");}
 return r;
}
function el(tag,text,className){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;}
function addFilter(button,key,value){button.type="button";button.dataset[key]=value;button.setAttribute("aria-pressed","false");button.addEventListener("click",()=>{const control=$(key);control.value=control.value===value?"":value;render();});}
function build(){
 $("mode").textContent=current===window.SAMPLE?"架空のサンプル":"ローカル診断";
 $("source").textContent=current.source;
 const sevCount=Object.fromEntries(order.map(s=>[s,0])),catCount=Object.fromEntries(cats.map(s=>[s,0]));
 for(const f of current.findings){sevCount[f.severity]++;catCount[f.category]++;}
 $("summary").replaceChildren(...order.map(s=>{const d=el("button",undefined,"stat "+s);addFilter(d,"severity",s);d.append(el("span",labels[s]),el("strong",String(sevCount[s])),el("small",captions[s]));return d;}));
 $("category-list").replaceChildren(...["",...cats].map(cat=>{const d=el("button",undefined,"category-button");addFilter(d,"category",cat);d.append(el("span",catLabels[cat]||"すべて"),el("small",String(cat?catCount[cat]:current.findings.length)));return d;}));
 const metrics=current.metrics;const fields=[["html_bytes","HTML",n=>n.toLocaleString()+" B"],["elements","要素",n=>n.toLocaleString()+"件"],["links","リンク",n=>n.toLocaleString()+"件"],["images","画像",n=>n.toLocaleString()+"件"],["fetch_ms","取得時間",n=>n.toLocaleString()+" ms"]];
 const values=metrics?fields.filter(([key])=>Number.isFinite(metrics[key])&&metrics[key]>=0):[];
 $("metrics").hidden=values.length===0;
 $("metrics").replaceChildren(...values.map(([key,label,format])=>{const d=el("div");d.append(el("span",label),el("strong",format(metrics[key])));return d;}));
 rows=[...current.findings].sort((a,b)=>order.indexOf(a.severity)-order.indexOf(b.severity)).map(f=>{
  const d=el("details",undefined,"item"),s=el("summary");
  s.append(el("span",labels[f.severity],"badge "+f.severity),el("strong",f.title),el("span",catLabels[f.category]+" · "+f.count+"件","meta"));
  const content=el("div",undefined,"details-body"),advice=el("div",undefined,"advice");
  advice.append(el("strong","推奨する対応"),el("p",f.recommendation));
  content.append(el("p",f.detail),advice);d.append(s,content);
  return {node:d,category:f.category,severity:f.severity,search:[f.title,f.detail,f.recommendation,catLabels[f.category]].join(" ").normalize("NFKC").toLowerCase()};
 });
 $("findings").replaceChildren(...rows.map(r=>r.node));
 render();
}
function render(){
 const cat=$("category").value,sev=$("severity").value,q=$("query").value.trim().normalize("NFKC").toLowerCase();
 let count=0;
 for(const r of rows){const match=(!cat||r.category===cat)&&(!sev||r.severity===sev)&&(!q||r.search.includes(q));if(r.node.hidden===match)r.node.hidden=!match;if(match)count++;}
 for(const button of $("summary").children)button.setAttribute("aria-pressed",String(button.dataset.severity===sev));
 for(const button of $("category-list").children)button.setAttribute("aria-pressed",String(button.dataset.category===cat));
 $("message").textContent=count+" / "+rows.length+" 項目";
 $("empty").hidden=count!==0;
}
function resetFilters(){for(const id of ["query","category","severity"])$(id).value="";}
function load(r){current=valid(r);resetFilters();$("error").hidden=true;build();}
for(const id of ["category","severity"])$(id).addEventListener("change",render);
$("query").addEventListener("input",render);
$("clear").addEventListener("click",()=>{resetFilters();render();});
$("reset").addEventListener("click",()=>load(window.SAMPLE));
$("open").addEventListener("click",()=>$("import").click());
$("import").addEventListener("change",async e=>{try{const file=e.target.files[0];if(!file)return;if(file.size>1024*1024)throw new Error("1 MiB以下の診断ファイル（JSON形式）を選択してください。");load(JSON.parse(await file.text()));}catch(err){$("error").textContent="読み込み失敗： "+(err instanceof SyntaxError?"診断ファイルの形式が不正です。":err.message);$("error").hidden=false;}finally{e.target.value="";}});
load(window.SAMPLE);