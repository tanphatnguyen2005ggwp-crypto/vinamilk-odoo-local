"""Provision the local A4.7 demonstration account; run only through setup_group_api.ps1."""

import base64
import json
import os

from odoo import Command


def configure(env, password):
    if len(password) < 24 or not password.isalnum():
        raise ValueError("Mật khẩu tài khoản API phải có ít nhất 24 ký tự chữ hoặc số.")
    env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                          mail_create_nosubscribe=True, mail_auto_subscribe_no_notify=True,
                          mail_notify_force_send=False, no_reset_password=True))
    company = env.ref("base.main_company")

    def owned(name, model, values):
        xmlid = "vinamilk_api_demo." + name
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            if record._name != model:
                raise ValueError("Sai loại bản ghi cấu hình API: " + name)
            record.write(values)
        else:
            record = env[model].create(values)
            env["ir.model.data"].create({"module": "vinamilk_api_demo", "name": name,
                                        "model": model, "res_id": record.id, "noupdate": True})
        return record

    internal = env.ref("base.group_user")
    group = env.ref("vinamilk_api_demo.group_api_crm", raise_if_not_found=False)
    if group:
        if group.implied_ids != internal:
            raise ValueError("Nhóm API có quyền kế thừa khác cấu hình dự kiến.")
    else:
        group = owned("group_api_crm", "res.groups", {
            "name": "Vinamilk API · Tiếp nhận lead của chính mình",
            "implied_ids": [Command.set(internal.ids)],
        })
    model = env["ir.model"]._get("crm.lead")
    owned("access_api_crm", "ir.model.access", {
        "name": "vinamilk.api.crm.own", "model_id": model.id, "group_id": group.id,
        "perm_read": True, "perm_write": True, "perm_create": True, "perm_unlink": False,
    })
    # A conditional GLOBAL rule cannot be widened by additive group rules.
    owned("rule_api_crm", "ir.rule", {
        "name": "Vinamilk API · Chỉ lead được giao cho tài khoản API",
        "model_id": model.id, "groups": [Command.clear()],
        "domain_force": "[('user_id', '=', user.id), ('company_id', 'in', company_ids + [False])] "
                        "if user.has_group('vinamilk_api_demo.group_api_crm') else []",
        "perm_read": True, "perm_write": True, "perm_create": True, "perm_unlink": True,
    })
    user = env.ref("vinamilk_api_demo.user_api_crm", raise_if_not_found=False)
    if not user and env["res.users"].with_context(active_test=False).search_count([("login", "=", "api.crm")]):
        raise ValueError("Login api.crm đã tồn tại ngoài cấu hình nhóm. Dừng để giữ tài khoản đó.")
    values = {
        "name": "API Vinamilk · Tiếp nhận tư vấn (A4.7 nhóm)", "login": "api.crm",
        "email": False, "active": True, "company_id": company.id,
        "company_ids": [Command.set(company.ids)], "groups_id": [Command.set((group | internal).ids)],
        "lang": "vi_VN", "tz": "Asia/Ho_Chi_Minh", "notification_type": "inbox",
        "password": password,
    }
    user = owned("user_api_crm", "res.users", values)
    if user.has_group("base.group_system") or user.has_group("vinamilk_crm_helpdesk.group_value_manager"):
        raise ValueError("Tài khoản API nhận quyền ngoài phạm vi dự kiến.")
    env.cr.commit()
    return {"login": user.login, "uid": user.id, "scope": "crm.lead owned by api.crm",
            "admin": False, "financial_reports": False}


if "env" in globals():
    payload = json.loads(base64.b64decode(os.environ["VINAMILK_API_SETUP_PAYLOAD"]))
    result = configure(env, payload["password"])
    print("VINAMILK_API_SETUP=" + json.dumps(result, ensure_ascii=True), flush=True)
elif __name__ == "__main__":
    import sys
    from tempfile import TemporaryDirectory
    from control import config_file, run_shell

    os.environ["VINAMILK_API_SETUP_PAYLOAD"] = sys.stdin.read().strip()
    with TemporaryDirectory() as folder:
        config = config_file(folder, os.environ["ODOO_DB_NAME"])
        run_shell(config, os.environ["ODOO_DB_NAME"], "setup_group_api.py")
