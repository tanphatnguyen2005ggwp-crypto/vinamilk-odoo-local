"""Đọc lại các ticket lịch sử vừa chuyển và đối chiếu nguồn."""

from collections import Counter
from zoneinfo import ZoneInfo

from migrate_helpdesk import MIGRATED_KEY, history_rows, lookup, ticket_values, user_by_login
from project import CUSTOM_ADDON, MEMBERS, TZ
from readback import confirm, verify


verify(env)
env = env(context=dict(env.context, active_test=False, lang="en_US"))
team = lookup(env, f"{CUSTOM_ADDON}.team_complaints")
users = {name: user_by_login(env, login) for name, login in MEMBERS.items()}
expected = ticket_values(env, history_rows(env), team, users)
tickets = env["helpdesk.ticket"].search([("company_id", "=", team.company_id.id),
                                        ("vinamilk_source_code", "!=", False)])
confirm(env["ir.config_parameter"].get_param(MIGRATED_KEY) and len(expected) == len(tickets),
        "số ticket lịch sử")
stages = Counter()
for ticket in tickets:
    code = ticket.vinamilk_source_code
    confirm(code in expected and lookup(env, f"{CUSTOM_ADDON}.history_{code}") == ticket, code)
    source = expected[code]
    confirm(ticket.number == code and ticket.team_id == team and
            ticket.sale_order_ids.ids == source["sale_order_ids"][0][2], f"mã/đơn {code}")
    for field in ("partner_id", "company_id", "channel_id", "category_id", "stage_id", "user_id"):
        confirm(ticket[field].id == source[field], f"{code} {field}")
    for field in ("vinamilk_received_at", "vinamilk_deadline", "vinamilk_result", "priority"):
        confirm(ticket[field] == source[field], f"{code} {field}")
    confirm(ticket.description == source["description"], f"{code} description")
    stages[ticket.stage_id.name] += 1
confirm(not env["mail.mail"].search_count([("model", "=", "helpdesk.ticket"), ("res_id", "in", tickets.ids)]),
        "hàng đợi mail của ticket lịch sử")
types = env["mail.activity.type"].search([("res_model", "=", "res.partner")])
confirm({"Gọi điện tư vấn", "Nhắc lịch mua lại", "Chăm sóc sau bán",
         "Khảo sát hài lòng", "Gửi ưu đãi"} <= set(types.mapped("name")), "loại hoạt động Contacts")
print(f"Helpdesk — {len(tickets)} ticket, liên kết và trường gốc khớp. Theo giai đoạn: {dict(stages)}.", flush=True)
print("Các mốc kiểm tra dùng múi giờ", ZoneInfo(TZ).key, flush=True)
