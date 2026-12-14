"""Хранилище: Yandex Object Storage по IAM-токену (в функции) или локальная папка (для тестов)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

S3 = "https://storage.yandexcloud.net"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


class NotFound(Exception):
    pass


class S3Store:
    def __init__(self, token_fn):
        self.token_fn = token_fn

    def _req(self, method, bucket, key="", query=None, data=None, headers=None):
        url = f"{S3}/{bucket}/" + urllib.parse.quote(key, safe="/")
        if query:
            url += "?" + urllib.parse.urlencode(query)
        h = {"X-YaCloud-SubjectToken": self.token_fn()}
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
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
