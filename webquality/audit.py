"""Static, intentionally conservative HTML checks."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, unquote
from collections import Counter
import re


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = self.title = ""
        self.meta = {}
        self.headings, self.images, self.links, self.controls, self.resources = [], [], [], [], []
        self.ids, self.labels = Counter(), set()
        self.canonical = []
        self.in_title = self.in_head = False
        self.link = None
        self.label_depth = self.blocking = self.elements = 0

    def handle_starttag(self, tag, attributes):
        a = {k: v or "" for k, v in attributes}
        self.elements += 1
        if a.get("id"):
            self.ids[a["id"]] += 1
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "head":
            self.in_head = True
        if tag == "title":
            self.in_title = True
        if tag == "meta" and a.get("name"):
            self.meta[a["name"].lower()] = a.get("content", "")
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical.append(a.get("href", ""))
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        if tag == "img":
            self.images.append(a)
            if self.link:
                self.link["text"] += a.get("alt", "")
        if tag == "a" and "href" in a:
            self.link = {"href": a["href"], "text": a.get("aria-label", "") or a.get("title", ""), "labelled": bool(a.get("aria-labelledby"))}
            self.links.append(self.link)
        if tag == "label":
            self.label_depth += 1
            if a.get("for"):
                self.labels.add(a["for"])
        if tag in ("input", "select", "textarea") and not (tag == "input" and a.get("type", "").lower() in ("hidden", "submit", "button", "reset", "image")):
            self.controls.append((a, self.label_depth > 0))
        if tag == "script" and self.in_head and a.get("src") and not ("async" in a or "defer" in a or a.get("type") == "module"):
            self.blocking += 1
        if tag in ("script", "iframe", "img", "source", "audio", "video", "embed") and a.get("src"):
            self.resources.append(a["src"])
        if tag == "link" and "stylesheet" in a.get("rel", "").lower().split():
            self.resources.append(a.get("href", ""))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False
        if tag == "a":
            self.link = None
        if tag == "label":
            self.label_depth = max(0, self.label_depth - 1)

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.link:
            self.link["text"] += data


def parse_html(data):
    page = Page()
    page.feed(data)
    page.close()
    return page


def check_page(page, size, base="", response=None):
    findings = []
    def rule(code, category, severity, title, count, detail, advice):
        findings.append({"code": code, "category": category, "severity": severity if count else "pass", "title": title,
                         "count": count, "detail": detail, "recommendation": advice})
    rule("SEO01", "SEO", "high", "ページタイトル", int(not page.title.strip()), "空の title を検出します。", "ページ固有の内容を簡潔に表す title を設定してください。")
    rule("SEO02", "SEO", "medium", "検索結果の説明", int(not page.meta.get("description", "").strip()), "meta description が未設定です。", "内容を正確に説明する文章を設定してください。検索表示は検索エンジンが決定します。")
    rule("SEO03", "SEO", "medium", "主要見出し", int(page.headings.count(1) != 1), "h1 が1つであることを目安に確認します。", "ページの主題を伝える見出し構造を確認してください。")
    rule("SEO04", "SEO", "medium", "インデックス制御", int(bool(re.search(r"\bnoindex\b", page.meta.get("robots","") + " " + (response.headers.get("x-robots-tag","") if response else "")),)), "noindex の有無を確認します。", "意図した検索除外か確認してください。不要な場合のみ解除します。")
    rule("SEO05", "SEO", "low", "正規URL", int(len(page.canonical) != 1 or not page.canonical[0].strip()), "canonical の有無・重複を確認します。", "必要に応じて正規URLを明示してください。")
    rule("A11Y01", "アクセシビリティ", "high", "文書の言語", int(not page.lang.strip()), "html lang の欠落を検出します。", "日本語ページなら lang=\"ja\" を指定してください。")
    rule("A11Y02", "アクセシビリティ", "high", "画像の代替テキスト", sum("alt" not in img for img in page.images), "alt 属性がない画像を数えます。空 alt の妥当性は手動確認です。", "情報画像に適切な代替文、装飾画像に空 alt を設定してください。")
    rule("A11Y03", "アクセシビリティ", "medium", "見出しの順序", sum(b>a+1 for a,b in zip(page.headings,page.headings[1:])), "見出しレベルの飛び越しを検出します。", "内容の階層と見出し構造を照合してください。")
    rule("A11Y04", "アクセシビリティ", "high", "フォームのラベル", sum(not (wrapped or (a.get("id") and a["id"] in page.labels) or a.get("aria-label") or a.get("aria-labelledby")) for a,wrapped in page.controls), "ラベルが静的に確認できないフォーム項目です。", "表示ラベルと入力欄を関連付け、読み上げを確認してください。")
    rule("A11Y05", "アクセシビリティ", "medium", "リンク名", sum(not (a["text"].strip() or a["labelled"]) for a in page.links), "読み上げ名が確認できないリンクです。", "目的を識別できるリンクテキストを付けてください。")
    rule("LINK01", "リンク", "medium", "ページ内アンカー", sum(bool(a["href"].startswith("#") and a["href"] != "#" and unquote(a["href"][1:]) not in page.ids) for a in page.links), "同一文書内で対象 ID が見つからないリンクです。", "リンク先のIDと綴りを確認してください。")
    rule("LINK02", "リンク", "medium", "重複ID", sum(n>1 for n in page.ids.values()), "複数要素に同じ ID が付いています。", "各IDを一意にしてください。")
    mixed = 0
    if base.startswith("https://"):
        mixed = sum(r.lower().startswith("http://") for r in page.resources)
    rule("LINK03", "リンク", "high", "混在コンテンツ", mixed, "HTTPSページがHTTPリソースを参照している可能性があります。", "HTTPSで配信可能なリソースを使ってください。")
    rule("PERF01", "パフォーマンス", "medium", "画像サイズ予約", sum(not (a.get("width") and a.get("height")) for a in page.images), "width・height のない画像。CSSによる予約は未評価です。", "画像の表示領域を事前確保してレイアウト変動を抑えてください。")
    rule("PERF02", "パフォーマンス", "medium", "描画を阻害する可能性", page.blocking, "head 内の同期外部スクリプトです。", "依存関係を確認し、可能な場合は defer などを使用してください。")
    rule("PERF03", "パフォーマンス", "low", "HTML転送量", int(size > 256 * 1024), f"HTML {size:,} バイト（256 KiBを目安とした診断）。", "不要なマークアップを整理してください。")
    if response:
        rule("PERF04", "パフォーマンス", "medium", "単回取得時間", int(response.milliseconds > 1500), f"{response.milliseconds:,} ms（HTML取得・リダイレクト込み、実測1回）。", "再計測しサーバー応答・ネットワークを分けて調査してください。")
        rule("LINK04", "リンク", "high", "HTTPS利用", int(not base.startswith("https://")), "最終URLがHTTPSかを確認します。", "HTTPSで提供してください。")
    return findings


def candidate_links(page, base):
    from .transport import normalize, AuditError
    target = normalize(base)
    seen = set()
    for a in page.links:
        try:
            href = a["href"]
            if not href or href.startswith("#"):
                continue
            next_target = normalize(urljoin(base, href))
            path = urlsplit(next_target.url)
            if next_target.origin != target.origin or path.query or next_target.url == target.url or re.search(r"(?:^|[/_.-])(logout|log-out|login|signout|sign-out|delete|remove|admin|checkout|unsubscribe|action)(?:[/_.-]|$)", unquote(path.path), flags=re.I):
                continue
            if next_target.url not in seen:
                seen.add(next_target.url)
                yield next_target.url
        except AuditError:
            continue
