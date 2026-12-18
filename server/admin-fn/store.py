"""Хранилище: Yandex Object Storage по IAM-токену (в функции), по статическим S3-ключам (в GitHub Actions) или локальная папка (для тестов)."""
import datetime
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

S3 = "https://storage.yandexcloud.net"
S3_HOST = "storage.yandexcloud.net"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


class NotFound(Exception):
    pass


class S3Store:
    def __init__(self, token_fn):
        self.token_fn = token_fn

    def _req(self, method, bucket, key="", query=None, data=None, headers=None, timeout=20):
        url = f"{S3}/{bucket}/" + urllib.parse.quote(key, safe="/")
        if query:
            url += "?" + urllib.parse.urlencode(query)
        h = {"X-YaCloud-SubjectToken": self.token_fn()}
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(key)
            body = e.read()[:300].decode("utf-8", "replace")
            raise RuntimeError(f"S3 {method} {bucket}/{key}: {e.code} {body}")

    def get(self, bucket, key):
        return self._req("GET", bucket, key)

    def put(self, bucket, key, data, ctype, cache="no-cache"):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self._req("PUT", bucket, key, data=data,
                  headers={"Content-Type": ctype, "Cache-Control": cache})

    def delete(self, bucket, key):
        try:
            self._req("DELETE", bucket, key)
        except NotFound:
            pass

    def list(self, bucket, prefix):
        keys, token = [], None
        while True:
            q = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
            if token:
                q["continuation-token"] = token
            root = ET.fromstring(self._req("GET", bucket, "", query=q))
            for c in root.findall(NS + "Contents"):
                keys.append(c.find(NS + "Key").text)
            if (root.findtext(NS + "IsTruncated") or "false") != "true":
                return keys
            token = root.findtext(NS + "NextContinuationToken")


def _sigv4_sign(key, msg):
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


class S3KeyStore(S3Store):
    """Yandex Object Storage по статическому ключу доступа (AWS SigV4, без сторонних библиотек)."""

    def __init__(self, access_key, secret_key, region="ru-central1", endpoint=S3):
        self.access_key = access_key.strip()
        self.secret_key = secret_key.strip()
        self.region = (region or "ru-central1").strip()
        self.endpoint = endpoint.rstrip("/")
        self.host = urllib.parse.urlparse(self.endpoint).netloc

    def _req(self, method, bucket, key="", query=None, data=None, headers=None, timeout=60):
        payload = data if isinstance(data, (bytes, bytearray)) else (data.encode("utf-8") if isinstance(data, str) else b"")
        canonical_uri = f"/{urllib.parse.quote(bucket, safe='-_.~')}/" + urllib.parse.quote(key, safe="/-_.~")
        q_items = sorted((str(k), str(v)) for k, v in (query or {}).items())
        canonical_qs = "&".join(
            f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
            for k, v in q_items
        )
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()

        sign_headers = {
            "host": self.host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        req_headers = {
            "Host": self.host,
            "X-Amz-Content-Sha256": payload_hash,
            "X-Amz-Date": amz_date,
        }
        for k, v in (headers or {}).items():
            req_headers[k] = v
            sign_headers[k.lower()] = str(v).strip()

        sorted_h = sorted(sign_headers.items())
        canonical_headers = "".join(f"{k}:{v}\n" for k, v in sorted_h)
        signed_headers = ";".join(k for k, _ in sorted_h)
        canonical_request = "\n".join([
            method, canonical_uri, canonical_qs, canonical_headers, signed_headers, payload_hash
        ])
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join([
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ])
        k_date = _sigv4_sign(("AWS4" + self.secret_key).encode("utf-8"), date_stamp)
        k_region = _sigv4_sign(k_date, self.region)
        k_service = _sigv4_sign(k_region, "s3")
        k_signing = _sigv4_sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        req_headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        url = f"{self.endpoint}{canonical_uri}" + (f"?{canonical_qs}" if canonical_qs else "")
        req = urllib.request.Request(url, data=payload if method in ("PUT", "POST") else None,
                                     method=method, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(key)
            body = e.read()[:300].decode("utf-8", "replace")
            raise RuntimeError(f"S3 {method} {bucket}/{key}: {e.code} {body}")


class LocalStore:
    """Папка вместо бакетов: <root>/<bucket>/<key>."""

    def __init__(self, root):
        self.root = root

    def _p(self, bucket, key):
        p = os.path.normpath(os.path.join(self.root, bucket, key))
        if not p.startswith(os.path.normpath(os.path.join(self.root, bucket))):
            raise ValueError("bad key")
        return p

    def get(self, bucket, key):
        try:
            with open(self._p(bucket, key), "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise NotFound(key)

    def put(self, bucket, key, data, ctype, cache="no-cache"):
        p = self._p(bucket, key)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)

    def delete(self, bucket, key):
        try:
            os.remove(self._p(bucket, key))
        except FileNotFoundError:
            pass

    def list(self, bucket, prefix):
        base = os.path.join(self.root, bucket)
        if not os.path.exists(base):
            return []
        out = []
        for r, _, names in os.walk(base):
            for n in names:
                k = os.path.relpath(os.path.join(r, n), base).replace(os.sep, "/")
                if k.startswith(prefix):
                    out.append(k)
        return sorted(out)


def get_json(store, bucket, key, default=None):
    try:
        return json.loads(store.get(bucket, key))
    except NotFound:
        return default


def put_json(store, bucket, key, obj):
    store.put(bucket, key, json.dumps(obj, ensure_ascii=False, indent=1), "application/json")
