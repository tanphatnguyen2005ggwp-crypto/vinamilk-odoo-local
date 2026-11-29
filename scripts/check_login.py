"""Kiểm tra đăng nhập HTTP, quyền quản trị và tải workbook trên Odoo đang chạy."""

import base64
import hashlib
import json
import os
import sys
from contextlib import closing
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from control import connection
from project import ADMINS, READY_KEY, STAFF, XML_MODULE


BASE_URL = "http://odoo:8069"


def post(opener, path, params):
    request = Request(
        BASE_URL + path, data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with opener.open(request, timeout=20) as response:
        return json.load(response)


def check(database, login, role, attachment_id, sha):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    admin = role == "admin"
    password = os.environ["TEAM_ADMIN_PASSWORD" if admin else "STAFF_PASSWORD"]
    session = post(opener, "/web/session/authenticate", {"db": database, "login": login, "password": password})
    result = session.get("result") or {}
    if not result.get("uid") or not result.get("is_internal_user"):
        raise ValueError(f"đăng nhập HTTP thất bại cho {login}")
    if bool(result.get("is_system")) != admin:
        raise ValueError(f"quyền Settings không khớp cho {login}")
    settings = post(opener, "/web/dataset/call_kw/ir.config_parameter/search_read", {
        "model": "ir.config_parameter", "method": "search_read",
        "args": [[["key", "=", READY_KEY]]], "kwargs": {"fields": ["key"]},
    })
    denied = settings.get("error", {}).get("data", {}).get("name") == "odoo.exceptions.AccessError"
    if not (bool(settings.get("result")) if admin else denied):
        raise ValueError(f"quyền truy cập cấu hình không khớp cho {login}")
    try:
        with opener.open(f"{BASE_URL}/web/content/{attachment_id}?download=1", timeout=20) as response:
            downloaded = hashlib.sha256(response.read()).hexdigest() == sha
    except HTTPError as exc:
        if exc.code not in (403, 404):
            raise
        downloaded = False
    if downloaded != admin:
        raise ValueError(f"quyền tải workbook không khớp cho {login}")
    direct = post(opener, "/web/dataset/call_kw/ir.attachment/read", {
        "model": "ir.attachment", "method": "read",
        "args": [[attachment_id], ["datas"]], "kwargs": {},
    })
    data = direct.get("result") or []
    if admin:
        if not data or hashlib.sha256(base64.b64decode(data[0]["datas"])).hexdigest() != sha:
            raise ValueError(f"quản trị viên không đọc được workbook qua ORM cho {login}")
    elif direct.get("error", {}).get("data", {}).get("name") != "odoo.exceptions.AccessError":
        raise ValueError(f"quyền đọc trực tiếp workbook không khớp cho {login}")
    print(f"HTTP đạt — {login} ({role})", flush=True)


def main():
    database = os.environ["ODOO_DB_NAME"]
    with closing(connection(database)) as db, db.cursor() as cursor:
        cursor.execute("SELECT value FROM ir_config_parameter WHERE key = %s", (READY_KEY,))
        sha = cursor.fetchone()
        cursor.execute(
            "SELECT res_id FROM ir_model_data WHERE module = %s AND name = 'workbook'", (XML_MODULE,),
        )
        attachment = cursor.fetchone()
    if not sha or not attachment:
        raise ValueError("chưa có workbook trong database; chạy bootstrap trước")
    for login, role in [(login, "admin") for login, _ in ADMINS] + list(STAFF.values()):
        check(database, login, role, attachment[0], sha[0])


if __name__ == "__main__":
    try:
        main()
    except (URLError, ValueError) as exc:
        sys.exit(f"Kiểm tra HTTP thất bại — {exc}")
