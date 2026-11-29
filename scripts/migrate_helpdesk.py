"""Chuyển lịch sử khiếu nại đã nhập thành ticket mà không sửa dữ liệu nền."""

import base64
import hashlib
from datetime import timezone
from io import BytesIO
from zoneinfo import ZoneInfo

from markupsafe import Markup
from odoo import Command
from odoo.tools import file_open
from openpyxl import load_workbook

from project import COUNTS, CUSTOM_ADDON, MEMBERS, READY_KEY, STAFF, STAGES, TEAMS, TZ, XML_MODULE
from source import COMPLAINTS, read_rows


MIGRATED_KEY = f"{CUSTOM_ADDON}.history_v1"
CRM_CONFIG_KEY = f"{CUSTOM_ADDON}.crm_config_v1"
STAGE_IDS = {
    "Tiếp nhận": "new", "Xác minh": "rejected", "Đang xử lý": "in_progress",
    "Chờ phản hồi": "awaiting", "Đã giải quyết": "done", "Đóng yêu cầu": "cancelled",
}
CHANNEL_IDS = {
    "Hotline": "helpdesk_mgmt.helpdesk_ticket_channel_phone",
    "Email": "helpdesk_mgmt.helpdesk_ticket_channel_email",
    "Facebook": f"{CUSTOM_ADDON}.channel_facebook",
    "Cửa hàng": f"{CUSTOM_ADDON}.channel_store",
}
CATEGORY_IDS = {
    "Giao trễ": "category_late", "Giao thiếu": "category_missing",
    "Giao sai": "category_wrong", "Chất lượng sản phẩm": "category_quality",
}
PRIORITIES = {"Thấp": "0", "Trung bình": "1", "Cao": "2", "Khẩn cấp": "3"}


def lookup(env, xml_id):
    record = env.ref(xml_id, raise_if_not_found=False)
    if not record or not record.exists():
        raise ValueError(f"Thiếu mã Odoo {xml_id}.")
    return record


def user_by_login(env, login):
    user = env["res.users"].search([("login", "=", login), ("share", "=", False)], limit=1)
    if not user:
        raise ValueError(f"Thiếu login nội bộ {login}.")
    return user


def history_rows(env):
    attachment = lookup(env, f"{XML_MODULE}.workbook")
    raw = attachment.raw
    digest = env["ir.config_parameter"].get_param(READY_KEY)
    if not raw or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Workbook đính kèm không khớp checksum đã nhập. Cần khôi phục bản workbook đã đối soát.")
    workbook = load_workbook(BytesIO(raw), read_only=True)
    try:
        if COMPLAINTS not in workbook:
            raise ValueError("Workbook nội bộ thiếu sheet Khiếu nại.")
        rows = read_rows(workbook, "Workbook đính kèm nội bộ", COMPLAINTS)
    finally:
        workbook.close()
    if len(rows) != COUNTS["complaint"]:
        raise ValueError(f"Cần {COUNTS['complaint']} khiếu nại gốc. Hiện có {len(rows)}.")
    return rows


def ticket_values(env, rows, team, users):
    values = {}
    for row in rows:
        code = row["Mã khiếu nại"]
        try:
            partner = lookup(env, f"{XML_MODULE}.contact_{row['Mã KH']}")
            order = lookup(env, f"{XML_MODULE}.order_{row['Mã đơn']}")
            note = lookup(env, f"{XML_MODULE}.complaint_{code}")
            stage = lookup(env, f"helpdesk_mgmt.helpdesk_ticket_stage_{STAGE_IDS[row['Trạng thái']]}")
            channel = lookup(env, CHANNEL_IDS[row["Kênh tiếp nhận"]])
            category = lookup(env, f"{CUSTOM_ADDON}.{CATEGORY_IDS[row['Loại khiếu nại']]}")
            user = users[row["Nhân viên phụ trách"]]
            priority = PRIORITIES[row["Mức độ ưu tiên"]]
        except (KeyError, ValueError) as exc:
            raise ValueError(f"{COMPLAINTS} {code}: {exc}") from exc
        if order.partner_id != partner or order.company_id != team.company_id:
            raise ValueError(f"{COMPLAINTS} {code}: sai khách hàng/công ty của đơn {row['Mã đơn']}.")
        if note.model != "sale.order" or note.res_id != order.id or note.subject != f"Khiếu nại {code}":
            raise ValueError(f"{COMPLAINTS} {code}: ghi chú lịch sử không khớp đơn.")
        received = row["Ngày tiếp nhận"].replace(tzinfo=ZoneInfo(TZ)).astimezone(timezone.utc).replace(tzinfo=None)
        values[code] = {
            "number": code, "vinamilk_source_code": code,
            "name": row["Loại khiếu nại"], "description": Markup("<p>{}</p>").format(row["Nội dung khiếu nại"]),
            "partner_id": partner.id, "sale_order_ids": [Command.set(order.ids)],
            "company_id": team.company_id.id, "team_id": team.id, "stage_id": stage.id,
            "channel_id": channel.id, "category_id": category.id, "user_id": user.id, "priority": priority,
            "vinamilk_received_at": received, "assigned_date": received,
            "vinamilk_deadline": row["Hạn xử lý"].date(), "vinamilk_result": row["Kết quả xử lý"],
        }
    return values


def configure_users(env, team, users):
    helper_logins = [STAFF[name][0] for name in ("Nguyên", "Thanh Nguyên")]
    helpers = env["res.users"].union(*(user_by_login(env, login) for login in helper_logins))
    managers = env["res.users"].union(*users.values())
    group_helpdesk = lookup(env, "helpdesk_mgmt.group_helpdesk_manager")
    group_reader = lookup(env, f"{CUSTOM_ADDON}.group_order_reader")
    group_lead = lookup(env, "crm.group_use_lead")
    allowed_teams = [lookup(env, f"{XML_MODULE}.team_{index}").id for index in range(1, len(TEAMS) + 1)]

    team.write({
        "user_ids": [Command.link(user.id) for user in managers | helpers],
        "user_id": users["Nguyên"].id,
        "vinamilk_sale_team_ids": [Command.set(allowed_teams)],
    })
    managers.write({"groups_id": [Command.link(group_helpdesk.id)]})
    helpers.write({"groups_id": [Command.link(group_reader.id)]})
    lookup(env, "base.group_user").write({"implied_ids": [Command.link(group_lead.id)]})


def configure_crm(env, params, users):
    if params.get_param(CRM_CONFIG_KEY):
        return
    online = lookup(env, f"{XML_MODULE}.team_2")
    online.write({"member_ids": [Command.link(users[name].id) for name in ("Phát", "Ngọc")]})
    if env["res.lang"].search_count([("code", "=", "vi_VN")]):
        for title, xml_id in STAGES:
            if xml_id:
                lookup(env, xml_id).with_context(lang="vi_VN").write({"name": title})
    params.set_param(CRM_CONFIG_KEY, "1")


def migrate(env):
    company = lookup(env, "base.main_company")
    env = env(context=dict(env.context, allowed_company_ids=[company.id], lang="en_US",
                           tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
                           mail_notify_force_send=False, mail_auto_subscribe_no_notify=True))
    params = env["ir.config_parameter"]
    team = lookup(env, f"{CUSTOM_ADDON}.team_complaints")
    users = {name: user_by_login(env, login) for name, login in MEMBERS.items()}
    values = ticket_values(env, history_rows(env), team, users)
    tickets = env["helpdesk.ticket"].with_context(active_test=False)
    existing = tickets.search([("company_id", "=", company.id), ("vinamilk_source_code", "!=", False)])
    existing_by_code = {ticket.vinamilk_source_code: ticket for ticket in existing}
    if existing_by_code.keys() - values.keys():
        raise ValueError("Có mã lịch sử ngoài danh sách gốc. Cần đối soát trước khi chuyển đổi.")
    if params.get_param(MIGRATED_KEY) and len(existing) != len(values):
        raise ValueError("Thiếu ticket đã chuyển trước đó. Cần đối soát trước khi tạo lại.")
    if not params.get_param(MIGRATED_KEY):
        configure_users(env, team, users)
    configure_crm(env, params, users)
    if company.uses_default_logo:
        with file_open(f"{CUSTOM_ADDON}/static/src/img/vinamilk-logo.jpg", "rb", env=env) as logo:
            company.logo = base64.b64encode(logo.read())
    added = 0
    for code, payload in values.items():
        if code in existing_by_code:
            if lookup(env, f"{CUSTOM_ADDON}.history_{code}") != existing_by_code[code]:
                raise ValueError(f"Mã Odoo của {code} không khớp ticket đã chuyển.")
            continue
        ticket = tickets.create(payload)
        env["ir.model.data"].create({
            "name": f"history_{code}", "module": CUSTOM_ADDON, "model": ticket._name,
            "res_id": ticket.id, "noupdate": True,
        })
        added += 1
    params.set_param(MIGRATED_KEY, "1")
    env.cr.commit()
    print(f"Khiếu nại gốc: {len(values)}. Ticket mới: {added}. Giữ nguyên: {len(existing)}.", flush=True)


if "env" in globals():
    migrate(env)
