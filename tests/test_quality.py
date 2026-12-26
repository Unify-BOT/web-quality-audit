import json
import ipaddress
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
from webquality.audit import parse_html, check_page, candidate_links
from webquality.transport import normalize, resolve, public_ip, AuditError, fetch, MAX_BYTES
from webquality.__main__ import run, render_html


class Quality(unittest.TestCase):
    def test_missing_fields(self):
        r = {f["code"]:f for f in check_page(parse_html('<html><img><a href="#x"></a><input><h1>x</h1><h3>y</h3>'),100)}
        for code in ("SEO01","SEO02","A11Y01","A11Y02","A11Y03","A11Y04","A11Y05","LINK01"):
            self.assertNotEqual(r[code]["severity"],"pass",code)

    def test_good_label_and_alt(self):
        p = parse_html('<html lang="ja"><title>x</title><h1>x</h1><label for="i">名</label><input id="i"><label>中<input></label><img alt=""><a href="#i">名</a>')
        r = {f["code"]:f for f in check_page(p,100)}
        for code in ("A11Y01","A11Y02","A11Y04","A11Y05","LINK01"):
            self.assertEqual(r[code]["severity"],"pass",code)

    def test_duplicate_mixed(self):
        r = {f["code"]:f for f in check_page(parse_html('<p id="x">x</p><img id="x" src="http://assets.example.com/a">'),100,"https://example.com/")}
        self.assertEqual(r["LINK02"]["count"],1)
        self.assertEqual(r["LINK03"]["count"],1)

    def test_links_bounded_candidates(self):
        p=parse_html('<a href="/normal">x</a><a href="/normal">x</a><a href="/logout">x</a><a href="/other?a=1">x</a><a href="https://elsewhere.com">x</a><a href="#x">x</a>')
        self.assertEqual(list(candidate_links(p,"https://example.com/")),["https://example.com/normal"])

    def test_cli_outputs_no_network(self):
        with tempfile.TemporaryDirectory() as d, patch("webquality.__main__.fetch") as network:
            folder = Path(d)
            p=folder/"input.html"; p.write_text('<title>Example</title><h1>Test</h1>',encoding="utf-8")
            j,h=folder/"result.json",folder/"result.html"
            with redirect_stdout(StringIO()):
                self.assertEqual(run(["--file",str(p),"--json",str(j),"--html",str(h)]),0)
            self.assertEqual(json.loads(j.read_text(encoding="utf-8"))["mode"],"file")
            self.assertIn("ウェブ品質診断",h.read_text(encoding="utf-8"))
            network.assert_not_called()
            with self.assertRaises(FileExistsError), redirect_stdout(StringIO()):
                run(["--file",str(p),"--json",str(j)])

    def test_file_size(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"input.html"; p.write_bytes(b"x"*(MAX_BYTES+1))
            with self.assertRaises(AuditError): run(["--file",str(p)])

    def test_japanese_help_and_errors(self):
        with redirect_stdout(StringIO()) as stdout, self.assertRaises(SystemExit) as result:
            run(["--help"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("端末内で実行するウェブ品質診断", stdout.getvalue())
        self.assertIn("使い方:", stdout.getvalue())
        with self.assertRaises(AuditError) as invalid:
            normalize("http://127.0.0.1/")
        self.assertIn("公開されていない", str(invalid.exception))

    def test_japanese_export_labels(self):
        report = {"source":"架空", "findings":[dict(severity="high",category="SEO",title="例",count=1,detail="説明",recommendation="対応")]}
        output=render_html(report)
        self.assertIn("<td>要修正</td><td>検索対策</td>",output)
        self.assertNotIn("<td>high</td>",output)


    def test_report_escape(self):
        bad="<script>alert(1)</script>"
        report={"source":bad,"findings":[dict(severity="low",category="SEO",title=bad,count=1,detail=bad,recommendation=bad)]}
        output=render_html(report)
        self.assertNotIn(bad,output)
        self.assertIn("&lt;script&gt;",output)


class Transport(unittest.TestCase):
    def test_unsafe_urls(self):
        for u in ("file:///tmp/x","http://127.0.0.1/","http://169.254.169.254/","http://10.0.0.1/","http://2130706433/","https://u:p@example.com","https://example.com:444/","https://localhost/","https://a.local","http://[::ffff:127.0.0.1]/","http://example.com\\@private.net/","http://example.com/\r\nfoo"):
            with self.subTest(url=u), self.assertRaises(AuditError):
                normalize(u)

    def test_public_url(self):
        self.assertEqual(normalize("https://EXAMPLE.com:443/a?q=1#anchor").url,"https://example.com/a?q=1")

    def test_special_ranges(self):
        for ip in ("192.0.0.8","192.88.99.1","224.0.0.1","100.64.0.1","64:ff9b::7f00:1","2002:7f00:1::"):
            self.assertFalse(public_ip(ipaddress.ip_address(ip)),ip)

    def test_dns_mixed_fails(self):
        answers=[(socket.AF_INET,socket.SOCK_STREAM,0,"",("8.8.8.8",443)), (socket.AF_INET,socket.SOCK_STREAM,0,"",("10.0.0.1",443))]
        with patch("socket.getaddrinfo",return_value=answers), self.assertRaises(AuditError):
            resolve(normalize("https://example.com"),time.monotonic()+1)

    def test_redirect_preflight(self):
        with patch("webquality.transport.resolve") as dns, self.assertRaises(AuditError):
            fetch("http://127.0.0.1/",time.monotonic()+1)
        dns.assert_not_called()

    def test_cross_origin_head(self):
        with patch("webquality.transport.resolve") as dns, self.assertRaises(AuditError):
            fetch("https://elsewhere.com",time.monotonic()+1,"HEAD",same_origin=("https","example.com",443))
        dns.assert_not_called()

