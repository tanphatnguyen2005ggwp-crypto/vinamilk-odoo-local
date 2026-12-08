"""Tạo dữ liệu chi phí có cấu trúc từ workbook nội bộ đã đối soát."""

import hashlib
import re
from io import BytesIO

from openpyxl import load_workbook

from project import READY_KEY, STAFF, XML_MODULE
from source import ACTIVITIES, PRODUCTS, read_rows


def migrate(env):
    env = env(context=dict(
        env.context, lang="en_US", tracking_disable=True, mail_create_nosubscribe=True,
        mail_create_nolog=True, mail_notify_force_send=False,
        mail_auto_subscribe_no_notify=True,
    ))
    company = env.ref("base.main_company")
    raw = env.ref(f"{XML_MODULE}.workbook").raw
    digest = hashlib.sha256(raw).hexdigest()
    if digest != env["ir.config_parameter"].get_param(READY_KEY):
        raise ValueError("Workbook không khớp bản đã nhập. Dừng chuyển dữ liệu chi phí.")
    book = load_workbook(BytesIO(raw), read_only=True)
    try:
        activities = read_rows(book, "Workbook đính kèm", ACTIVITIES)
        products = read_rows(book, "Workbook đính kèm", PRODUCTS)
    finally:
        book.close()
    product_costs = {row["Mã SP"]: float(row["Giá vốn"]) for row in products}
    costs = env["vinamilk.service.cost"].with_company(company)
    existing = {cost.source_code: cost for cost in costs.search([
        ("company_id", "=", company.id), ("source_code", "!=", False),
    ])}
    added = 0
    for row in activities:
        code = row["Mã hoạt động"]
        partner = env.ref(f"{XML_MODULE}.contact_{row['Mã KH']}")
        source_note = env.ref(f"{XML_MODULE}.activity_{code}")
        if code in existing:
            cost = existing[code]
            if (cost.partner_id != partner or cost.source_message_id != source_note
                    or cost.source_workbook_sha256 != digest
                    or cost.recorded_total != float(row["Chi phí phục vụ (VNĐ)"])
                    or cost.duration_minutes != float(row["Thời gian xử lý (phút)"])):
                raise ValueError(f"Hoạt động nguồn {code} không khớp dữ liệu đã chuyển.")
            continue
        activity_type = env["mail.activity.type"].with_context(lang="vi_VN").search([
            ("name", "=", row["Loại hoạt động"]),
        ], limit=1)
        if not activity_type:
            raise ValueError(f"Thiếu loại hoạt động {row['Loại hoạt động']}.")
        login = STAFF[row["Nhân viên thực hiện"]][0]
        user = env["res.users"].search([("login", "=", login)], limit=1)
        if not user:
            raise ValueError(f"Thiếu tài khoản thực hiện {login}.")
        values = {
            "name": f"{code} · {row['Loại hoạt động']}", "company_id": company.id,
            "partner_id": partner.id, "date": row["Ngày thực hiện"].date(),
            "activity_type_id": activity_type.id, "user_id": user.id,
            "duration_minutes": float(row["Thời gian xử lý (phút)"]),
            "costing_basis": "legacy_total", "recorded_total": float(row["Chi phí phục vụ (VNĐ)"]),
            "state": "done", "source_code": code, "source_message_id": source_note.id,
            "source_note": row["Ghi chú / Kết quả"], "source_workbook_sha256": digest,
        }
        order_codes = set(re.findall(r"\bDH\d+\b", row["Ghi chú / Kết quả"]))
        ticket_codes = set(re.findall(r"\bKN\d+\b", row["Ghi chú / Kết quả"]))
        order = env["sale.order"]
        ticket = env["helpdesk.ticket"]
        if len(order_codes) == 1:
            order = env.ref(f"{XML_MODULE}.order_{next(iter(order_codes))}", raise_if_not_found=False)
            if order and order.partner_id == partner and order.company_id == company:
                values["order_id"] = order.id
        if len(ticket_codes) == 1:
            ticket = env.ref("vinamilk_crm_helpdesk.history_" + next(iter(ticket_codes)), raise_if_not_found=False)
            if ticket and ticket.partner_id == partner and ticket.company_id == company:
                if not values.get("order_id") or order in ticket.sale_order_ids:
                    values["ticket_id"] = ticket.id
        costs.create(values)
        added += 1
    imported = costs.search([("company_id", "=", company.id), ("source_code", "!=", False)])
    if len(imported) != len(activities):
        raise ValueError("Số hoạt động chi phí nguồn không khớp workbook.")
    refs = env["ir.model.data"].search([
        ("module", "=", XML_MODULE), ("model", "=", "sale.order.line"),
    ])
    snapshots = env["vinamilk.sale.cost"].with_company(company)
    captured = set(snapshots.search([("line_id", "in", refs.mapped("res_id"))]).line_id.ids)
    for line in env["sale.order.line"].browse(refs.mapped("res_id")).exists():
        if line.id in captured:
            continue
        code = line.product_id.default_code
        if code not in product_costs:
            raise ValueError(f"Thiếu giá vốn nguồn cho sản phẩm {code}.")
        snapshots.create({
            "line_id": line.id, "product_id": line.product_id.id, "uom_id": line.product_uom.id,
            "unit_cost": line.product_id.uom_id._compute_price(product_costs[code], line.product_uom),
            "cost_basis": "source_estimate", "source_workbook_sha256": digest,
        })
    report_ref = env["ir.model.data"].search([
        ("module", "=", "vinamilk_crm_helpdesk"), ("name", "=", "value_analysis_source_2026"),
    ], limit=1)
    if not report_ref:
        report = env["vinamilk.value.analysis"].create({
            "name": "Đối soát chi phí và giá trị khách hàng 06–11/2026",
            "company_id": company.id, "date_from": "2026-06-01", "date_to": "2026-11-30",
        })
        report.action_compute()
        env["ir.model.data"].create({
            "module": "vinamilk_crm_helpdesk", "name": "value_analysis_source_2026",
            "model": report._name, "res_id": report.id, "noupdate": True,
        })
    env.cr.commit()
    print(
        f"Chi phí nguồn: {len(imported)} hoạt động; mới {added}; "
        f"{sum(imported.mapped('duration_minutes')):g} phút; "
        f"{sum(imported.mapped('total_cost')):,.0f} VND.", flush=True,
    )


if "env" in globals():
    migrate(env)
