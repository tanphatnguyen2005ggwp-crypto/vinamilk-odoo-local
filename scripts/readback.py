"""Đối soát dữ liệu và kiểm tra nhóm quyền bằng ORM."""

import hashlib
from collections import Counter
from datetime import timezone
from zoneinfo import ZoneInfo

from project import ADMINS, COUNTS, GROUPS, LEAD_COUNTS, MODULES
from project import ORDER_LINES, ORDER_STATES, ORDER_SUBJECT, READY_KEY, REVENUE, STAFF, TEAMS, TZ, XML_MODULE


MODELS = {
    "product": "product.template", "contact": "res.partner", "lead": "crm.lead",
    "order": "sale.order", "line": "sale.order.line", "complaint": "mail.message",
    "activity": "mail.message",
}


def confirm(condition, message):
    if not condition:
        raise RuntimeError(f"Đối soát thất bại — {message}")


def seeded(env, prefix):
    records = env["ir.model.data"].search([
        ("module", "=", XML_MODULE), ("name", "=like", prefix + r"\_%"), ("model", "=", MODELS[prefix]),
    ])
    ids = env[MODELS[prefix]].browse(records.mapped("res_id")).exists()
    confirm(len(records) == len(ids) == len(set(ids.ids)) == COUNTS[prefix], f"số lượng {prefix}")
    return {item.name.removeprefix(prefix + "_"): ids.browse(item.res_id) for item in records}


def source_date(value):
    return value.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(TZ)).replace(tzinfo=None)


def verify(env, source=None):
    env = env(context=dict(env.context, active_test=False, lang="en_US"))
    if source:
        from source import ACTIVITIES, COMPLAINTS, CONTACTS, LEADS, PRODUCTS

    modules = env["ir.module.module"].search([("name", "in", MODULES), ("state", "=", "installed")])
    confirm(set(modules.mapped("name")) == set(MODULES) and not any(modules.mapped("demo")), "app hoặc demo")
    company = env.ref("base.main_company")
    confirm(company.name == "Vinamilk Shop" and company.currency_id.name == "VND"
            and company.partner_id.tz == TZ, "công ty, tiền tệ hoặc múi giờ")
    data = {prefix: seeded(env, prefix) for prefix in MODELS}
    products, contacts, leads, orders, order_lines = (data[p] for p in ("product", "contact", "lead", "order", "line"))
    for code, product in products.items():
        confirm(product.default_code == code and product.image_1920, f"ảnh hoặc mã {code}")
    image_refs = env["ir.attachment"].search([
        ("res_model", "=", "product.template"), ("res_field", "=", "image_1920"),
        ("res_id", "in", [product.id for product in products.values()]),
    ])
    confirm(len(image_refs) == len(products) and all(image_refs.mapped("store_fname")), "ảnh trong filestore")
    for code, contact in contacts.items():
        confirm(contact.ref == code and contact.phone.startswith("0") and contact.category_id, f"liên hệ {code}")
    confirm(sum(lead.stage_id.is_won and lead.active for lead in leads.values()) == LEAD_COUNTS["Thành công"],
            "số lead Won")
    confirm(sum(not lead.active and lead.probability == 0 and bool(lead.lost_reason_id)
                for lead in leads.values()) == LEAD_COUNTS["Thất bại"], "số lead Lost")
    for code, lead in leads.items():
        confirm(lead.name.startswith(code) and lead.source_id and lead.user_id and lead.date_open, f"lead {code}")
        confirm(not lead.partner_id or lead.partner_id in contacts.values(), f"liên kết khách của {code}")

    states, status_lines, team_lines, team_amount = Counter(), Counter(), Counter(), Counter()
    all_lines = {line.id for line in order_lines.values()}
    imported_lines_seen = set()
    for code, order in orders.items():
        note = env.ref(f"{XML_MODULE}.order_note_{code}")
        status = note.subject.removeprefix(ORDER_SUBJECT)
        confirm(note.model == order._name and note.res_id == order.id, f"ghi chú nguồn {code}")
        confirm(order.name == code and order.state == ORDER_STATES.get(status) and order.currency_id.name == "VND"
                and order.partner_id in contacts.values() and order.user_id, f"đơn {code}")
        states[order.state] += 1
        team = order.team_id.name
        lines = order.order_line
        ids = set(lines.ids)
        confirm(ids and ids <= all_lines, f"các dòng của đơn {code}")
        imported_lines_seen.update(ids)
        status_lines[status] += len(ids)
        team_lines[team] += len(ids)
        confirm(not order.amount_tax and order.amount_total == sum(lines.mapped("price_subtotal"))
                and not order.invoice_ids, f"tiền hoặc hóa đơn {code}")
        if order.state == "sale":
            team_amount[team] += order.amount_total
        confirm(all(line.product_id.product_tmpl_id in products.values() and not line.tax_id
                    for line in lines), f"sản phẩm hoặc thuế dòng {code}")
    confirm(imported_lines_seen == all_lines and status_lines == ORDER_LINES, "số dòng theo trạng thái")
    confirm(sum(team_amount.values()) == REVENUE, "doanh thu đơn xác nhận")
    confirm({team: (team_lines[team], team_amount[team]) for team in team_lines} == TEAMS,
            "số dòng hoặc doanh thu theo team")

    for key, targets in (("complaint", orders), ("activity", contacts)):
        model = next(iter(targets.values()))._name
        target_ids = {record.id for record in targets.values()}
        for code, note in data[key].items():
            confirm(note.model == model and note.res_id in target_ids and note.subtype_id == env.ref("mail.mt_note")
                    and note.is_internal and code in note.subject and note.body and note.date and note.author_id
                    and not note.notification_ids, f"chatter {code}")
    workbook = env.ref(f"{XML_MODULE}.workbook")
    confirm(not workbook.public and workbook.res_model == "ir.config_parameter" and workbook.store_fname
            and hashlib.sha256(workbook.raw).hexdigest() == env["ir.config_parameter"].get_param(READY_KEY),
            "workbook lưu riêng trong filestore")

    if source:
        for row in source.rows[PRODUCTS]:
            code = row["Mã SP"]
            product = products[code]
            confirm(product.name == row["Tên sản phẩm"] and product.categ_id.name == row["Danh mục"]
                    and product.uom_id.name == row["Đơn vị tính"] and product.list_price == row["Giá bán"]
                    and product.standard_price == row["Giá vốn"], f"dữ liệu Excel {code}")
        for row in source.rows[CONTACTS]:
            code = row["Mã KH"]
            contact = contacts[code]
            confirm(contact.name == row["Họ tên"] and contact.phone == row["SĐT"] and contact.email == row["Email"]
                    and contact.street == row["Địa chỉ"] and row["Nhóm khách hàng"] in contact.category_id.mapped("name"),
                    f"dữ liệu Excel {code}")
        for row in source.rows[LEADS]:
            code = row["Mã Lead"]
            lead = leads[code]
            status = lead.stage_id.name if lead.active else "Thất bại"
            confirm(status == row["Trạng thái"] and (lead.partner_id.ref or "") == row["Mã KH (nếu có)"]
                    and source_date(lead.date_open) == row["Ngày tiếp nhận"]
                    and lead.user_id.login == STAFF[row["Nhân viên phụ trách"]][0]
                    and lead.source_id.name == row["Nguồn tiếp cận"]
                    and lead.expected_revenue == row["Doanh thu dự kiến"], f"dữ liệu Excel {code}")
        for code, rows in source.orders.items():
            row = rows[0]
            order = orders[code]
            confirm(order.partner_id.ref == row["Mã KH"] and source_date(order.date_order) == row["Ngày mua"]
                    and order.team_id.name == row["Sales Team"]
                    and order.user_id.login == STAFF[row["Nhân viên bán hàng"]][0], f"dữ liệu Excel {code}")
            expected = Counter((r["Mã SP"], float(r["Số lượng"]), float(r["Đơn giá"]), float(r["_amount"]))
                               for r in rows)
            actual = Counter((line.product_id.default_code, line.product_uom_qty, line.price_unit, line.price_subtotal)
                             for line in order.order_line)
            confirm(actual == expected, f"chi tiết dòng Excel {code}")
        for row in source.rows[COMPLAINTS]:
            code = row["Mã khiếu nại"]
            note = data["complaint"][code]
            confirm(note.res_id == orders[row["Mã đơn"]].id and row["Mã KH"] in note.body
                    and source_date(note.date) == row["Ngày tiếp nhận"], f"dữ liệu Excel {code}")
        for row in source.rows[ACTIVITIES]:
            code = row["Mã hoạt động"]
            note = data["activity"][code]
            confirm(note.res_id == contacts[row["Mã KH"]].id and source_date(note.date) == row["Ngày thực hiện"],
                    f"dữ liệu Excel {code}")

    print("\n| Dữ liệu Odoo | Số lượng |")
    print("| --- | ---: |")
    for label, key in (("Sản phẩm có ảnh", "product"), ("Khách hàng", "contact"), ("Lead", "lead"),
                       ("Đơn", "order"), ("Dòng đơn", "line"), ("Khiếu nại", "complaint"),
                       ("Hoạt động CSKH", "activity")):
        print(f"| {label} | {len(data[key])} |")
    print(f"Lead Won/Lost: {LEAD_COUNTS['Thành công']}/{LEAD_COUNTS['Thất bại']}; "
          f"trạng thái đơn: {dict(sorted(states.items()))}.")
    print("Dòng theo trạng thái nguồn:", dict(status_lines))
    for team in TEAMS:
        print(f"{team}: {team_lines[team]} dòng; {team_amount[team]:,.0f} VND doanh thu xác nhận.")
    print(f"Tổng doanh thu xác nhận: {sum(team_amount.values()):,.0f} VND. Filestore và liên kết đạt.\n", flush=True)


class RollbackCheck(Exception):
    pass


def check_access(env, workbook):
    for login, role in [(login, "admin") for login, _ in ADMINS] + list(STAFF.values()):
        user = env["res.users"].search([("login", "=", login)], limit=1)
        confirm(user and user.with_user(user).has_group("base.group_user"), f"người dùng nội bộ {login}")
        scoped = user.with_user(user)
        for group in ("base.group_system", "base.group_erp_manager", "account.group_account_manager",
                      "sales_team.group_sale_manager"):
            confirm(scoped.has_group(group) == (role == "admin"), f"nhóm {group} của {login}")
        for group in GROUPS[role]:
            confirm(scoped.has_group(group), f"nhóm {group} của {login}")
        can_download = workbook.with_user(user).has_access("read")
        confirm(can_download == (role == "admin"), f"quyền đọc workbook của {login}")
        confirm(env["res.users"].with_user(user).has_access("write") == (role == "admin"),
                f"quyền sửa người dùng của {login}")
        if role == "sales":
            sales = env["sale.order"].sudo()
            own = sales.search([("user_id", "=", user.id)], limit=1)
            other = sales.search([("user_id", "!=", user.id), ("user_id", "!=", False)], limit=1)
            confirm(own and own.with_user(user).has_access("write") and other
                    and not other.with_user(user).has_access("read"), f"quy tắc đơn phụ trách của {login}")
            confirm(env["crm.lead"].with_user(user).has_access("create"), f"quyền CRM của {login}")
        elif role == "invoice":
            confirm(env["account.move"].with_user(user).has_access("create"), f"quyền lập hóa đơn của {login}")
            sales = env["sale.order"].with_user(user)
            confirm(not sales.has_access("create") and not sales.has_access("unlink")
                    and not scoped.has_group("sales_team.group_sale_salesman"), f"giới hạn bán hàng của {login}")
        elif role == "service":
            confirm(not env["sale.order"].with_user(user).has_access("read")
                    and not env["account.move"].with_user(user).has_access("read"), f"giới hạn CSKH của {login}")
            contact = next(iter(seeded(env, "contact").values())).with_user(user)
            try:
                with env.cr.savepoint():
                    contact.with_context(mail_create_nosubscribe=True).message_post(
                        body="Kiểm tra quyền ghi chú CSKH", message_type="comment", subtype_xmlid="mail.mt_note",
                    )
                    raise RollbackCheck
            except RollbackCheck:
                pass
        print(f"Quyền ORM đạt — {login} ({role})", flush=True)
