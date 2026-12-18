#!/usr/bin/env python3
"""Отправка очереди публикаций Telegram из бакета aktuality-admin-data.

Yandex Cloud Functions не может достучаться до api.telegram.org, поэтому функция
кабинета (aktuality-admin) складывает задания в social/tg-queue/*.json и запускает
workflow .github/workflows/tg-queue.yml через workflow_dispatch.

Этот скрипт работает на раннере GitHub Actions (или локально с --local):
  python3 tools/flush_tg_queue.py [--list] [--check] [--dry-run] [--local <dir>]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server" / "admin-fn"))

import social  # noqa: E402
from store import LocalStore, S3KeyStore  # noqa: E402


def make_store(local_dir: str | None):
    if local_dir:
        return LocalStore(local_dir)
    ak = (os.environ.get("YC_S3_ACCESS_KEY") or "").strip()
    sk = (os.environ.get("YC_S3_SECRET_KEY") or "").strip()
    if not (ak and sk):
        return None
    region = (os.environ.get("YC_S3_REGION") or "ru-central1").strip()
    endpoint = (os.environ.get("YC_S3_ENDPOINT") or "https://storage.yandexcloud.net").strip()
    return S3KeyStore(ak, sk, region=region, endpoint=endpoint)


def main() -> None:
    ap = argparse.ArgumentParser(description="Разбор очереди публикаций Telegram кабинета Актуалити")
    ap.add_argument("--list", action="store_true", help="Показать задания в очереди без отправки")
    ap.add_argument("--check", action="store_true", help="Проверить доступ бота к каналу (getMe/getChat/getChatMember) без отправки")
    ap.add_argument("--dry-run", action="store_true", help="Проверить очередь и файлы без отправки в Telegram")
    ap.add_argument("--local", help="Локальная папка вместо Yandex Object Storage (для тестов)")
    args = ap.parse_args()

    data_bucket = (os.environ.get("DATA_BUCKET") or "aktuality-admin-data").strip()
    site_bucket = (os.environ.get("SITE_BUCKET") or "aktuality.ru").strip()
    st = make_store(args.local)

    if args.list:
        if not st:
            print(json.dumps({"ok": False, "error": "Нужны YC_S3_ACCESS_KEY и YC_S3_SECRET_KEY (или --local)"}, ensure_ascii=False))
            sys.exit(1)
        jobs = social.queue_list(st, data_bucket)
        print(json.dumps({"count": len(jobs), "jobs": jobs}, ensure_ascii=False, indent=2))
        return

    check_only = args.check or os.environ.get("CHECK_ONLY", "").lower() in ("1", "true", "yes")
    dry = args.dry_run or os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")

    if not st and not check_only:
        print(json.dumps({"ok": False, "error": "Нужны YC_S3_ACCESS_KEY и YC_S3_SECRET_KEY (или --local)"}, ensure_ascii=False))
        sys.exit(1)

    res = social.process_tg_queue(st, data_bucket if st else None, site_bucket, dry=dry, check_only=check_only)
    print(json.dumps(res, ensure_ascii=False, indent=2))

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"sent={len(res.get('sent') or [])}\n")
            f.write(f"failed={len(res.get('failed') or [])}\n")
            f.write(f"retrying={len(res.get('retrying') or [])}\n")

    if not res.get("ok") or res.get("error"):
        sys.exit(1)


if __name__ == "__main__":
    main()
