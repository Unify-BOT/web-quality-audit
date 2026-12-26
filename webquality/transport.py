"""Bounded HTTP transport. Resolve first, then dial only a vetted numeric IP."""
from __future__ import annotations

import http.client
import ipaddress
import queue
import re
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 4
REDIRECTS = {301, 302, 303, 307, 308}
# Transition addresses can conceal an IPv4 destination.
BLOCK_V4 = tuple(map(ipaddress.ip_network, ("192.0.0.0/24", "192.88.99.0/24", "198.18.0.0/15")))
BLOCK_V6 = tuple(map(ipaddress.ip_network, ("::/96", "64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16")))


class AuditError(Exception):
    """Expected input or transport failure."""


@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str
    port: int
    path: str

    @property
    def origin(self):
        return self.scheme, self.host, self.port


@dataclass
class Response:
    target: Target
    status: int
    headers: dict[str, str]
    body: bytes
    milliseconds: int
    redirects: int


def normalize(raw: str) -> Target:
    if not isinstance(raw, str) or not raw or len(raw) > 2048 or re.search(r"[\x00-\x20\x7f\\]", raw):
        raise AuditError("URLに使用できない文字や空白があります。")
    try:
        u = urlsplit(raw)
        host = u.hostname
        port = u.port or (443 if u.scheme == "https" else 80)
        if u.scheme not in {"http", "https"} or not host or u.username is not None or u.password is not None:
            raise AuditError("認証情報を含まないHTTP(S) URLのみ指定できます。")
        if "%" in host or port != (443 if u.scheme == "https" else 80):
            raise AuditError("標準ポートのHTTP(S)のみ対応し、ゾーンIDは使用できません。")
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            host = host.rstrip(".").encode("idna").decode("ascii").lower()
            if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", host):
                raise AuditError("公開サイトの完全なホスト名を指定してください。")
            if host.rsplit(".", 1)[-1].isdigit() or host.endswith((".localhost", ".local", ".internal", ".home.arpa", ".test", ".invalid", ".example", ".onion")):
                raise AuditError("特殊用途・不明確なホスト名は指定できません。")
            authority = host
        else:
            if not public_ip(ip):
                raise AuditError("公開されていないIPアドレスは指定できません。")
            host = str(ip)
            authority = f"[{host}]" if ip.version == 6 else host
        path = quote(u.path or "/", safe="/%:@!$&'()*+,;=~-._")
        query = quote(u.query, safe="/?%:@!$&'()*+,;=~-._")
        if not path.startswith("/"):
            raise AuditError("URLのパスが不正です。")
        return Target(urlunsplit((u.scheme, authority, path, query, "")), u.scheme, host, port, path + ("?" + query if query else ""))
    except (ValueError, UnicodeError) as exc:
        raise AuditError("URLの形式が不正です。") from exc


def public_ip(ip) -> bool:
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        return False
    if ip.version == 4 and any(ip in network for network in BLOCK_V4):
        return False
    if ip.version == 6 and (ip.ipv4_mapped is not None or any(ip in network for network in BLOCK_V6)):
        return False
    return True


def remain(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise AuditError("通信時間の上限を超えました。")
    return left


def resolve(target: Target, deadline: float):
    """Reject mixed public/private answers; never resolve again while connecting."""
    result = queue.Queue(maxsize=1)

    def worker():
        try:
            result.put(socket.getaddrinfo(target.host, target.port, type=socket.SOCK_STREAM))
        except OSError:
            result.put(None)

    threading.Thread(target=worker, daemon=True).start()
    try:
        answers = result.get(timeout=remain(deadline))
    except queue.Empty as exc:
        raise AuditError("DNSの名前解決が時間切れです。") from exc
    if not answers:
        raise AuditError("DNSの名前解決に失敗しました。")
    addresses = []
    for family, _, _, _, addr in answers:
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise AuditError("対応していないアドレス形式です。")
        ip = ipaddress.ip_address(addr[0])
        if not public_ip(ip):
            raise AuditError("DNSが非公開のアドレスを返しました。")
        pair = (family, addr)
        if pair not in addresses:
            addresses.append(pair)
    return addresses[:4]


class PinnedConnection(http.client.HTTPConnection):
    def __init__(self, target, addresses, deadline):
        super().__init__(target.host, target.port, timeout=remain(deadline))
        self.target, self.addresses, self.deadline = target, addresses, deadline
        self.guard = None
        self.timer = threading.Timer(remain(deadline), self.abort)
        self.timer.daemon = True
        self.timer.start()

    def abort(self):
        if self.guard is not None:
            try:
                self.guard.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def finish(self):
        self.timer.cancel()
        self.close()
        if self.guard is not None:
            self.guard.close()

    def connect(self):
        for family, addr in self.addresses:
            s = socket.socket(family, socket.SOCK_STREAM)
            try:
                s.settimeout(remain(self.deadline))
                s.connect(addr)
                if self.target.scheme == "https":
                    s.settimeout(remain(self.deadline))
                    s = ssl.create_default_context().wrap_socket(s, server_hostname=self.target.host)
                s.settimeout(remain(self.deadline))
                self.guard = s
                self.sock = s
                return
            except (OSError, AuditError):
                s.close()
                remain(self.deadline)
        raise AuditError("検証済みアドレスへの接続またはTLS認証に失敗しました。")


def fetch(raw: str, deadline: float, method="GET", same_origin=None) -> Response:
    """One navigation; maximum 5 requests, no cookies/auth/proxy or compression."""
    start = time.monotonic()
    target = normalize(raw)
    seen = set()
    for hop in range(MAX_REDIRECTS + 1):
        if target.url in seen:
            raise AuditError("転送先が循環しています。")
        seen.add(target.url)
        if same_origin is not None and target.origin != same_origin:
            raise AuditError("リンクの転送先が検査対象のオリジンを離れました。")
        request_deadline = min(deadline, time.monotonic() + 5)
        addresses = resolve(target, request_deadline)
        conn = PinnedConnection(target, addresses, request_deadline)
        try:
            conn.request(method, target.path, headers={"User-Agent": "WebQualityAudit/1.0 (manual audit)", "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1", "Accept-Encoding": "identity", "Connection": "close"})
            res = conn.getresponse()
            headers = {k.lower(): v for k, v in res.getheaders()}
            # Combine indexing directives rather than dropping duplicated headers.
            robots = res.headers.get_all("X-Robots-Tag", [])
            if robots:
                headers["x-robots-tag"] = ", ".join(robots)
            remain(request_deadline)
            if res.status in REDIRECTS:
                location = headers.get("location")
                if not location or hop == MAX_REDIRECTS:
                    raise AuditError("転送先が指定されていないか、転送上限を超えました。")
                target = normalize(urljoin(target.url, location))
                continue
            body = bytearray()
            if method != "HEAD" and 200 <= res.status < 300:
                media = headers.get("content-type", "").split(";")[0].strip().lower()
                if media not in ("text/html", "application/xhtml+xml"):
                    raise AuditError("HTML形式の応答ではありません。")
                if headers.get("content-encoding", "identity").lower().strip() not in ("", "identity"):
                    raise AuditError("圧縮された応答には対応していません。")
                if res.length is not None and res.length > MAX_BYTES:
                    raise AuditError("HTMLの容量が2 MiBを超えています。")
                while True:
                    left = remain(request_deadline)
                    # HTTPConnection may release its own socket on Connection: close.
                    raw_socket = getattr(getattr(getattr(res.fp, "raw", None), "_sock", None), "settimeout", None)
                    if raw_socket is not None:
                        raw_socket(left)
                    chunk = res.read1(min(65536, MAX_BYTES + 1 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise AuditError("HTMLの容量が2 MiBを超えています。")
            return Response(target, res.status, headers, bytes(body), round((time.monotonic() - start) * 1000), hop)
        except (OSError, http.client.HTTPException) as exc:
            raise AuditError("HTTP通信に失敗したか、時間切れになりました。") from exc
        finally:
            conn.finish()
    raise AuditError("転送回数の上限を超えました。")
