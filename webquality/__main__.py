"""Command-line entry point; no third-party packages."""
import argparse
import json
import sys
import time
from pathlib import Path
from html import escape
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
from .audit import parse_html, check_page, candidate_links
from .transport import AuditError, MAX_BYTES, fetch


class JapaneseArgumentParser(argparse.ArgumentParser):
    def format_usage(self):
        return super().format_usage().replace("usage:", "使い方:", 1)

    def format_help(self):
        return super().format_help().replace("usage:", "使い方:", 1)

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "引数エラー： " + (message if "必要です" in message else "指定した引数が正しくありません。 --help で使い方を確認してください。") + "\n")


def clean_source(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme,parts.netloc,parts.path,"",""))


def render_html(report):
    priorities = {"high":"要修正","medium":"要確認","low":"改善候補","pass":"検出なし"}
    categories = {"SEO":"検索対策","アクセシビリティ":"利用しやすさ","パフォーマンス":"表示性能"}
    def row(f):
        values = (priorities[f["severity"]], categories.get(f["category"], f["category"]), f["title"], f["count"], f["detail"], f["recommendation"])
        return "<tr>"+"".join("<td>"+escape(str(v))+"</td>" for v in values)+"</tr>"
    rows = "".join(row(f) for f in report["findings"])
    return """<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>ウェブ品質診断</title><style>body{font:16px system-ui;color:#202934;margin:2rem auto;max-width:1100px;padding:0 16px}table{border-collapse:collapse;width:100%}td,th{padding:10px;text-align:left;border-bottom:1px solid #ccc;vertical-align:top}th{background:#e9eef3}tr:has(td:first-child:where(:not(:empty))){line-height:1.5}td:first-child{font-weight:bold}.scroll{overflow:auto}</style><h1>ウェブ品質診断</h1><p>""" + escape(report["source"]) + """</p><p>静的診断・要手動確認。個人用のローカルレポートです。</p><div class="scroll"><table><thead><tr><th>優先度</th><th>分類</th><th>項目</th><th>件数</th><th>内容</th><th>対応</th></tr></thead><tbody>""" + rows + "</tbody></table></div></html>"


def run(argv=None):
    p = JapaneseArgumentParser(description="端末内で実行するウェブ品質診断", add_help=False)
    p._optionals.title = "指定できる引数"
    p.add_argument("-h", "--help", action="help", help="この説明を表示して終了")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", type=Path, help="手元のHTMLファイルを診断（UTF-8・通信なし）")
    g.add_argument("--url", help="検査を許可された公開URLを1件診断")
    p.add_argument("--base-url", help="ファイルの基準URLを指定（通信なし）")
    p.add_argument("--check-links", action="store_true", help="同一オリジンのリンク応答を最大8件確認（任意）")
    p.add_argument("--json", type=Path, help="診断結果をJSONファイルへ保存")
    p.add_argument("--html", type=Path, help="診断結果をHTMLファイルへ保存")
    args = p.parse_args(argv)
    if args.check_links and not args.url or args.base_url and not args.file:
        p.error("--check-links には --url、--base-url には --file が必要です。")
    response = None
    deadline = time.monotonic() + 25
    if args.file:
        if not args.file.is_file():
            raise AuditError("通常のHTMLファイルを指定してください。")
        with args.file.open("rb") as fp:
            data = fp.read(MAX_BYTES+1)
        source = args.file.name
        base = args.base_url or ""
    else:
        response = fetch(args.url, deadline)
        if not 200 <= response.status < 300:
            raise AuditError(f"HTTP応答コード: {response.status}")
        data = response.body
        base = response.target.url
        source = clean_source(base)
    if len(data) > MAX_BYTES:
        raise AuditError("HTMLが2 MiBを超えています。")
    try:
        page = parse_html(data.decode("utf-8-sig"))
    except UnicodeError as exc:
        raise AuditError("現在はUTF-8形式のHTMLのみ対応しています。") from exc
    findings = check_page(page, len(data), base, response)
    links = []
    if args.check_links:
        for url in list(candidate_links(page, base))[:8]:
            if time.monotonic() >= deadline:
                break
            try:
                result = fetch(url, deadline, method="HEAD", same_origin=response.target.origin)
                status = result.status
                state = "broken" if status in (404,410) else "ok" if 200 <= status < 300 else "unknown"
            except AuditError:
                status, state = None, "unknown"
            links.append({"url": clean_source(url), "status": status, "state": state})
            time.sleep(min(.2, max(0, deadline-time.monotonic())))
        broken = sum(x["state"]=="broken" for x in links)
        uncertain = sum(x["state"]=="unknown" for x in links)
        findings.append({"code":"LINK05","category":"リンク","severity":"high" if broken else "low" if uncertain else "pass",
                         "title":"同一オリジンの応答", "count":broken+uncertain,
                         "detail":f"{len(links)}件試行: 404/410 {broken}件、未確認 {uncertain}件。HEADによる限定的な確認です。",
                         "recommendation":"対象ページの存在とアクセス権を個別に確認してください。"})
    report = {"schema_version":1,"generated_at":datetime.now(timezone.utc).isoformat(),"source":source,
              "mode":"url" if args.url else "file","metrics":{"html_bytes":len(data),"elements":page.elements,
              "links":len(page.links),"images":len(page.images),"fetch_ms":response.milliseconds if response else None},
              "findings":findings,"link_checks":links}
    content = json.dumps(report, ensure_ascii=False, indent=2)
    for path, body in ((args.json,content),(args.html,render_html(report))):
        if path:
            with path.open("x",encoding="utf-8",newline="\n") as fp:
                fp.write(body+"\n")
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(content)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except (AuditError, OSError, ValueError) as exc:
        # Never echo raw URI, body, headers or transport traceback.
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
        message = str(exc) if isinstance(exc, AuditError) else "出力先に同名ファイルがあります。" if isinstance(exc, FileExistsError) else "ファイルの入出力または入力形式を確認してください。"
        print("診断に失敗しました： "+message,file=sys.stderr)
        raise SystemExit(2)
