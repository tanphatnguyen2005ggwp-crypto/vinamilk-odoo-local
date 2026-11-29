"""Nạp dữ liệu qua ORM trong giao dịch của Odoo shell."""

import base64
import os
from collections import Counter, defaultdict
from datetime import timezone
from zoneinfo import ZoneInfo

from markupsafe import Markup
from odoo import Command

from project import ADMINS, GROUPS, ORDER_STATES, ORDER_SUBJECT, READY_KEY, STAFF, STAGES
from project import TEAMS, TZ, WORKBOOK_NAME, XML_MODULE
from readback import check_access, confirm, verify
from source import ACTIVITIES, COMPLAINTS, CONTACTS, LEADS, PRODUCTS, Source


LOCAL_TZ = ZoneInfo(TZ)
QUIET = dict(tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
             mail_notify_force_send=False, mail_auto_subscribe_no_notify=True, no_reset_password=True)


def to_utc(value):
    return value.replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc).replace(tzinfo=None)


def lines(items):
    return Markup("<br/>").join(
        Markup("<strong>{}</strong> {}").format(key, value) for key, value in items
    )


class Seed:
    def __init__(self, env):
        self.env = env

    def add(self, key, model, values):
        if self.env.ref(f"{XML_MODULE}.{key}", raise_if_not_found=False):
            raise RuntimeError(f"Mã nhập {key} đã tồn tại khi bắt đầu nạp mới.")
        record = self.env[model].create(values)
        self.env["ir.model.data"].create({
            "module": XML_MODULE, "name": key, "model": model, "res_id": record.id, "noupdate": True,
        })
        return record

    def internal_note(self, key, target, subject, body, author, date):
        # Ghi chú chatter được tạo trực tiếp để tránh thông báo tới người theo dõi.
        return self.add(key, "mail.message", {
            "model": target._name, "res_id": target.id, "message_type": "comment",
            "subtype_id": self.env.ref("mail.mt_note").id, "is_internal": True,
            "subject": subject, "body": body, "author_id": author.partner_id.id,
            "date": to_utc(date),
        })


def create_users(seed, company, lang):
    env = seed.env
    accounts = [(name, login, "admin") for login, name in ADMINS]
    accounts += [(name, login, role) for name, (login, role) in STAFF.items()]
    users = {}
    for name, login, role in accounts:
        if env["res.users"].with_context(active_test=False).search_count([("login", "=", login)]):
            raise RuntimeError(f"Login {login} đã tồn tại trong database trước khi nhập.")
        groups = [env.ref(xml_id).id for xml_id in ("base.group_user", *GROUPS[role])]
        users[name] = env["res.users"].create({
            "name": name, "login": login, "tz": TZ, "lang": lang,
            "email": f"{login.split('@')[0]}@vinamilk.test",
            "company_id": company.id, "company_ids": [Command.set([company.id])],
            "groups_id": [Command.set(groups)],
            "password": os.environ["TEAM_ADMIN_PASSWORD" if role == "admin" else "STAFF_PASSWORD"],
        })
    env.ref("base.user_admin").write({"active": False})
    return users


def seed_products(seed, source):
    products = {}
    categories = {}
    units = {}
    for row in source.rows[PRODUCTS]:
        category = row["Danh mục"]
        if category not in categories:
            categories[category] = seed.add(f"category_{len(categories) + 1}", "product.category", {
                "name": category,
            })
        unit = row["Đơn vị tính"]
        if unit not in units:
            index = len(units) + 1
            unit_category = seed.add(f"uom_category_{index}", "uom.category", {"name": unit})
            units[unit] = seed.add(f"uom_{index}", "uom.uom", {
                "name": unit, "category_id": unit_category.id, "uom_type": "reference", "rounding": 1,
            })
        code = row["Mã SP"]
        template = seed.add(f"product_{code}", "product.template", {
            "name": row["Tên sản phẩm"], "default_code": code,
            "type": "consu", "categ_id": categories[category].id,
            "uom_id": units[unit].id, "uom_po_id": units[unit].id,
            "list_price": float(row["Giá bán"]), "standard_price": float(row["Giá vốn"]),
            "taxes_id": [Command.clear()], "supplier_taxes_id": [Command.clear()],
            "image_1920": base64.b64encode(source.images[code]),
        })
        products[code] = template.product_variant_id
    return products


def seed_contacts(seed, source):
    contacts = {}
    tags = {}
    for row in source.rows[CONTACTS]:
        tag = row["Nhóm khách hàng"]
        if tag not in tags:
            tags[tag] = seed.add(f"segment_{len(tags) + 1}", "res.partner.category", {"name": tag})
        code = row["Mã KH"]
        contacts[code] = seed.add(f"contact_{code}", "res.partner", {
            "name": row["Họ tên"], "ref": code, "phone": row["SĐT"], "email": row["Email"],
            "street": row["Địa chỉ"], "category_id": [Command.set([tags[tag].id])],
            "customer_rank": 1, "country_id": seed.env.ref("base.vn").id,
        })
    return contacts


def seed_leads(seed, source, contacts, users, teams):
    env = seed.env
    stages = {}
    sources = {}
    for index, (name, xml_id) in enumerate(STAGES, 1):
        values = {"name": name, "sequence": index * 10, "is_won": name == "Thành công", "fold": False}
        if xml_id:
            stage = env.ref(xml_id)
            stage.write(values)
        else:
            stage = seed.add(f"stage_{index}", "crm.stage", values)
        stages[name] = stage
    reason = seed.add("lost_reason", "crm.lost.reason", {"name": "Excel không ghi lý do"})
    for row in source.rows[LEADS]:
        channel = row["Nguồn tiếp cận"]
        if channel not in sources:
            sources[channel] = env["utm.source"].search([("name", "=", channel)], limit=1)
            if not sources[channel]:
                sources[channel] = seed.add(f"source_{len(sources)}", "utm.source", {"name": channel})
        user = users[row["Nhân viên phụ trách"]]
        status = row["Trạng thái"]
        stage = stages[status] if status not in ("Thành công", "Thất bại") else stages["Tiếp nhận"]
        contact = contacts.get(row["Mã KH (nếu có)"])
        date = row["Ngày tiếp nhận"]
        code = row["Mã Lead"]
        lead = seed.add(f"lead_{code}", "crm.lead", {
            "type": "opportunity", "name": f"{code} — {row['Nhu cầu']}", "stage_id": stage.id,
            "description": lines((
                ("Mã Lead", code), ("Khách hàng nguồn", row["Khách hàng"]),
                ("Ngày tiếp nhận (Việt Nam)", date.strftime("%d/%m/%Y %H:%M")),
                ("Nhu cầu", row["Nhu cầu"]), ("Trạng thái nguồn", status),
            )),
            "contact_name": row["Khách hàng"], "partner_id": contact.id if contact else False,
            "expected_revenue": float(row["Doanh thu dự kiến"]), "source_id": sources[channel].id,
            "user_id": user.id, "team_id": teams["Team Bán hàng Online"].id,
        })
        if status == "Thành công":
            lead.action_set_won()
        elif status == "Thất bại":
            lead.action_set_lost(lost_reason_id=reason.id)
        lead.write({"date_open": to_utc(date)})


def seed_orders(seed, source, contacts, products, users, teams, pricelist):
    orders = {}
    for code, rows in source.orders.items():
        row = rows[0]
        user = users[row["Nhân viên bán hàng"]]
        date = row["Ngày mua"]
        order = seed.add(f"order_{code}", "sale.order", {
            "name": code, "partner_id": contacts[row["Mã KH"]].id, "date_order": to_utc(date),
            "user_id": user.id, "team_id": teams[row["Sales Team"]].id, "pricelist_id": pricelist.id,
        })
        occurrences = Counter()
        for item in rows:
            product_code = item["Mã SP"]
            occurrences[product_code] += 1
            product = products[product_code]
            seed.add(f"line_{code}_{product_code}_{occurrences[product_code]}", "sale.order.line", {
                "order_id": order.id, "product_id": product.id, "product_uom": product.uom_id.id,
                "product_uom_qty": float(item["Số lượng"]), "price_unit": float(item["Đơn giá"]),
                "tax_id": [Command.clear()], "discount": 0,
            })
        state = ORDER_STATES[row["Trạng thái"]]
        if state == "sale":
            order.action_confirm()
            order.write({"date_order": to_utc(date)})
        elif state == "sent":
            order.write({"state": "sent"})
        elif state == "cancel":
            order.with_context(disable_cancel_warning=True).action_cancel()
        status = row["Trạng thái"]
        seed.internal_note(f"order_note_{code}", order, ORDER_SUBJECT + status,
                           lines((
                               ("Mã đơn", code), ("Trạng thái nguồn", status),
                               ("Ghi chú / Lý do từ chối", row["Ghi chú / Lý do từ chối"]),
                           )), user, date)
        orders[code] = order
    return orders


def seed_history(seed, source, contacts, orders, users):
    for sheet, key, target_key, targets, label, employee, date_field, prefix in (
        (COMPLAINTS, "Mã khiếu nại", "Mã đơn", orders, "Khiếu nại",
         "Nhân viên phụ trách", "Ngày tiếp nhận", "complaint"),
        (ACTIVITIES, "Mã hoạt động", "Mã KH", contacts, "Hoạt động CSKH",
         "Nhân viên thực hiện", "Ngày thực hiện", "activity"),
    ):
        for row in source.rows[sheet]:
            code = row[key]
            body = lines((title, value.strftime("%d/%m/%Y %H:%M") if hasattr(value, "strftime") else value)
                         for title, value in row.items() if title != "_row")
            seed.internal_note(f"{prefix}_{code}", targets[row[target_key]], f"{label} {code}",
                               body, users[row[employee]], row[date_field])


def import_source(env, source):
    params = env["ir.config_parameter"]
    if prior := params.get_param(READY_KEY):
        if prior != source.digest:
            raise RuntimeError(
                "Workbook khác bản đã nhập vào database này. Dùng lại workbook gốc để đối soát "
                "hoặc dùng một Compose project riêng để nhập từ đầu."
            )
        verify(env, source)
        print("Dữ liệu đã nhập trước đó. Hoàn tất đối soát lần chạy lại.", flush=True)
        return

    company = env.ref("base.main_company")
    env = env(context=dict(env.context, **QUIET, lang="en_US", allowed_company_ids=[company.id]))
    company = company.with_env(env)
    params = env["ir.config_parameter"]
    seed = Seed(env)
    company.write({
        "name": "Vinamilk Shop", "country_id": env.ref("base.vn").id,
        "currency_id": env.ref("base.VND").id,
    })
    company.partner_id.tz = TZ
    env["account.chart.template"].try_loading("vn", company, install_demo=False)
    active_language = env["res.lang"].search([("code", "=", os.environ["ODOO_LANG"])], limit=1)
    lang = active_language.code or "en_US"
    if not active_language:
        print(f"Odoo chưa kích hoạt {os.environ['ODOO_LANG']}; dùng en_US.", flush=True)
    users = create_users(seed, company, lang)
    params.set_param("sales_team.membership_multi", True)
    member_names = defaultdict(set)
    for rows in source.orders.values():
        row = rows[0]
        member_names[row["Sales Team"]].add(row["Nhân viên bán hàng"])
    member_names["Team Bán hàng Online"].update(row["Nhân viên phụ trách"] for row in source.rows[LEADS])
    teams = {}
    for index, team in enumerate(TEAMS, 1):
        sales_members = [users[name].id for name in sorted(member_names[team]) if STAFF[name][1] == "sales"]
        teams[team] = seed.add(f"team_{index}", "crm.team", {
            "name": team, "company_id": company.id, "use_opportunities": True,
            "member_ids": [Command.set(sales_members)],
        })
    pricelist = seed.add("vnd_pricelist", "product.pricelist", {
        "name": "Vinamilk Shop VND", "currency_id": company.currency_id.id, "company_id": company.id,
    })
    products = seed_products(seed, source)
    contacts = seed_contacts(seed, source)
    seed_leads(seed, source, contacts, users, teams)
    orders = seed_orders(seed, source, contacts, products, users, teams, pricelist)
    seed_history(seed, source, contacts, orders, users)

    params.set_param(READY_KEY, source.digest)
    guard = params.search([("key", "=", READY_KEY)], limit=1)
    workbook = seed.add("workbook", "ir.attachment", {
        "name": WORKBOOK_NAME, "raw": source.workbook,
        "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "res_model": guard._name, "res_id": guard.id, "public": False,
    })
    seed.add("workbook_access_rule", "ir.rule", {
        "name": "Vinamilk Shop — Workbook dành cho quản trị viên",
        "model_id": env.ref("base.model_ir_attachment").id,
        "domain_force": f"[] if user.has_group('base.group_system') else [('id', '!=', {workbook.id})]",
    })
    env.flush_all()
    confirm(not env["mail.mail"].search_count([]), "có thư trong hàng đợi sau khi nhập")
    confirm(not env["mail.activity"].search_count([
        ("res_model", "in", ["sale.order", "res.partner", "crm.lead"]),
    ]), "có hoạt động chờ trên đơn, liên hệ hoặc lead sau khi nhập")
    verify(env, source)
    check_access(env, workbook)
    env.cr.commit()
    print("Đã nạp thành công và commit giao dịch Odoo.", flush=True)


import_source(env, Source("/input/source.xlsx", "/input/images"))
