"""Kiểm thử ranh giới Helpdesk trên bản sao, không lưu bản ghi thử."""

import os
from datetime import timedelta

from markupsafe import Markup
from odoo import Command, fields
from odoo.exceptions import ValidationError

from migrate_helpdesk import lookup, user_by_login
from project import CUSTOM_ADDON, MEMBERS, STAFF, XML_MODULE
from readback import RollbackCheck, confirm


def test(env):
    if not os.environ.get("VINAMILK_COMPOSE_PROJECT", "").startswith("vinamilk-odoo-lab-") or \
            not env["ir.config_parameter"].get_param("database.is_neutralized"):
        raise ValueError("Chỉ được kiểm thử ghi trên bản sao cách ly đã neutralize.")
    team = lookup(env, f"{CUSTOM_ADDON}.team_complaints")
    employee = user_by_login(env, STAFF["Nguyên"][0])
    receiver = user_by_login(env, STAFF["Thanh Nguyên"][0])
    admin = user_by_login(env, MEMBERS["Nguyên"])
    accountant = user_by_login(env, STAFF["Kế toán demo"][0])
    history = lookup(env, f"{CUSTOM_ADDON}.history_KN001")
    order = history.sale_order_ids
    other = next(item for item in env["sale.order"].search([("id", "!=", order.id)])
                 if item.partner_id != order.partner_id and item.team_id in team.vinamilk_sale_team_ids)
    confirm(order.with_user(employee).has_access("read") and not order.with_user(employee).has_access("write"),
            "nhân viên Helpdesk đọc được đơn đúng phạm vi và không sửa được")
    confirm(history.with_user(employee).has_access("write") and history.with_user(admin).has_access("write")
            and not history.with_user(accountant).has_access("read"), "quyền ticket theo đối tượng")
    model = env["helpdesk.ticket"].with_user(employee)
    today = model._vinamilk_today()
    past = today - timedelta(days=1)
    due_example = {
        "name": "EC213 kiểm tra quá hạn", "description": Markup("<p>Dữ liệu thử</p>"),
        "partner_id": order.partner_id.id, "sale_order_ids": [Command.set(order.ids)],
        "team_id": team.id, "user_id": employee.id, "vinamilk_received_at": fields.Datetime.now() - timedelta(days=4),
        "vinamilk_deadline": past,
    }
    try:
        with env.cr.savepoint():
            ticket = model.create(due_example)
            unscoped = env["sale.order"].create({"partner_id": order.partner_id.id, "team_id": False})
            confirm(not unscoped.with_user(employee).has_access("read"), "nhân viên không được đọc đơn ngoài nhóm")
            confirm(ticket.vinamilk_overdue and model.search_count([("id", "=", ticket.id),
                                                                   ("vinamilk_overdue", "=", True)]) == 1,
                    "quá hạn từ ngày hôm sau")
            waiting = lookup(env, "helpdesk_mgmt.helpdesk_ticket_stage_awaiting")
            ticket.write({"stage_id": waiting.id, "user_id": receiver.id})
            confirm(ticket.vinamilk_overdue and ticket.with_user(receiver).has_access("read"),
                    "chờ phản hồi còn quá hạn, người nhận xem được sau bàn giao")
            for label in ("done", "cancelled"):
                stage = lookup(env, f"helpdesk_mgmt.helpdesk_ticket_stage_{label}")
                ticket.with_user(receiver).write({"stage_id": stage.id, "vinamilk_result": "Đã kiểm tra"})
                confirm(not ticket.vinamilk_overdue, f"loại {label} khỏi quá hạn")
            for deadline in (False, today, today + timedelta(days=1)):
                ticket.write({"stage_id": waiting.id, "vinamilk_deadline": deadline})
                confirm(not ticket.vinamilk_overdue, f"trường hợp hạn {deadline}")
            for bad_values in ({"sale_order_ids": [Command.set(other.ids)]},
                               {"vinamilk_deadline": today - timedelta(days=30)}):
                try:
                    with env.cr.savepoint():
                        ticket.write(bad_values)
                except ValidationError:
                    pass
                else:
                    raise AssertionError("ORM chấp nhận liên kết hoặc hạn không hợp lệ.")
            raise RollbackCheck
    except RollbackCheck:
        pass
    print("Đạt quyền admin/Helpdesk/kế toán, phạm vi đơn, bàn giao, kiểm tra liên kết và hạn theo giờ Việt Nam.")


test(env)
