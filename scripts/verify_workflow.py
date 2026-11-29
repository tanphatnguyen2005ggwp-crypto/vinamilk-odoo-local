"""Đọc lại bằng chứng ca UI đã thực hiện trên bản sao EC213."""

import os

from migrate_helpdesk import lookup, user_by_login
from project import MEMBERS, XML_MODULE
from readback import confirm


def authored(record, user, text):
    return any(message.author_id == user.partner_id and text in message.body for message in record.message_ids)


def verify_workflow(env):
    if not os.environ.get("VINAMILK_COMPOSE_PROJECT", "").startswith("vinamilk-odoo-lab-") or \
            not env["ir.config_parameter"].get_param("database.is_neutralized"):
        raise ValueError("Chỉ đọc ca kiểm thử ở project thử đã neutralize.")
    env = env(context=dict(env.context, active_test=False, lang="en_US"))
    people = {name: user_by_login(env, login) for name, login in MEMBERS.items()}
    customer = lookup(env, f"{XML_MODULE}.contact_KH001")
    lead = env["crm.lead"].search([("name", "=", "EC213 LAB — Tiếp nhận và bán hàng")])
    lost = env["crm.lead"].search([("name", "=", "EC213 LAB — Nhánh Lost")])
    order = env["sale.order"].search([("opportunity_id", "=", lead.id)])
    ticket = env["helpdesk.ticket"].search([("name", "=", "EC213 LAB — Khiếu nại giao thiếu S00002")])
    confirm(len(lead) == len(lost) == len(order) == len(ticket) == 1, "phát hiện ca UI liên tục")

    phat, ngoc, nguyen, thanh = (people[name] for name in ("Phát", "Ngọc", "Nguyên", "Thanh Nguyên"))
    confirm(lead.create_uid == phat and lead.user_id == ngoc and lead.partner_id == customer
            and lead.source_id.name == "Hotline" and lead.type == "opportunity"
            and authored(lead, phat, "bàn giao Ngọc"), "tác giả tiếp nhận và người nhận cơ hội")
    confirm(bool(lead.activity_ids.filtered(lambda act: act.create_uid == phat and act.user_id == phat
                                            and "gọi xác nhận nhu cầu" in act.summary)), "lịch gọi")
    confirm(lost.create_uid == phat and not lost.active and lost.lost_reason_id and lost.probability == 0,
            "nhánh Lost và người tạo")
    print("ĐẠT UI Phát — lead, lịch gọi, liên kết khách, chuyển cơ hội cho Ngọc, nhánh Lost.")

    confirm(order.create_uid == ngoc and order.user_id == ngoc and order.partner_id == customer
            and order.state == "sale" and lead.stage_id.is_won and lead.probability == 100,
            "đơn, người bán, khách và Won")
    confirm(len(order.order_line) == 1 and order.order_line.product_id.default_code == "SP001"
            and order.order_line.product_uom_qty == 2 and order.amount_total == 730000, "dòng báo giá UI")
    print(f"ĐẠT UI Ngọc — {order.name} đã xác nhận và cơ hội Won, 2 SP001, 730.000 VND.")

    confirm(ticket.create_uid == nguyen and ticket.user_id == thanh and ticket.partner_id == customer
            and ticket.sale_order_ids == order and ticket.closed and not ticket.vinamilk_overdue
            and authored(ticket, nguyen, "Đã đối chiếu số lượng 2"), "tác giả và bàn giao ticket")
    stages = {value.new_value_char for msg in ticket.message_ids.filtered(lambda msg: msg.author_id == nguyen.partner_id)
              for value in msg.tracking_value_ids if value.field_id.name == "stage_id"}
    confirm({"Xác minh", "Đang xử lý", "Chờ phản hồi", "Đã giải quyết", "Đóng yêu cầu"} <= stages,
            "lịch sử đủ chuyển stage của Ngọc Nguyên")
    print(f"ĐẠT UI Ngọc Nguyên — {ticket.number} gắn đơn, đủ giai đoạn và bàn giao Thanh Nguyên.")

    confirm("Khách hàng trung thành" in customer.category_id.mapped("name")
            and authored(customer, thanh, "Đã hỏi tình trạng giao đơn")
            and authored(customer, thanh, "Đã khảo sát sau HT00002"), "tag và hai kết quả CSKH")
    confirm(not env["mail.mail"].search_count([("state", "=", "sent"), ("model", "=", "helpdesk.ticket"),
                                               ("res_id", "=", ticket.id)]), "ca Helpdesk không gửi email")
    print("ĐẠT UI Thanh Nguyên — lịch sử đơn, cập nhật tag, hoàn tất hai hoạt động có kết quả.")
    print("ĐẠT UI luồng nhóm — cùng khách KH001 xuyên suốt, có dấu vết người thực hiện và bàn giao.")


verify_workflow(env)
