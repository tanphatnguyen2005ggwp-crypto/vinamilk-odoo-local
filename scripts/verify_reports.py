"""So sánh dữ liệu báo cáo CRM và Sales với cache trong workbook."""

from collections import Counter
from io import BytesIO

from openpyxl import load_workbook

from migrate_helpdesk import lookup
from project import ORDER_STATES, REVENUE, TEAMS, XML_MODULE
from readback import confirm, seeded, source_date
from source import SUMMARY


env = env(context=dict(env.context, active_test=False, lang="en_US"))
leads = list(seeded(env, "lead").values())
orders = list(seeded(env, "order").values())
attachment = lookup(env, f"{XML_MODULE}.workbook")
with BytesIO(attachment.raw) as source_bytes:
    book = load_workbook(source_bytes, read_only=True, data_only=True)
    try:
        sheet = book[SUMMARY]
        rows = list(sheet.iter_rows(min_row=5, max_row=10, max_col=6, values_only=True))
    finally:
        book.close()

lead_by_month = Counter(source_date(lead.date_open).strftime("%m/%Y") for lead in leads)
source_totals = Counter(lead.source_id.name for lead in leads)
won = sum(lead.active and lead.stage_id.is_won for lead in leads)
lost = sum(not lead.active and lead.probability == 0 for lead in leads)
confirm((len(leads), won, lost) == (25, 13, 5), "CRM mẫu số gồm cả Lost")
sales_report = env["sale.report"].search([
    ("order_reference", "in", [f"sale.order,{order.id}" for order in orders]),
])
line_by_month = Counter()
sold_by_month = Counter()
sold_by_team = Counter()
for row in sales_report:
    month = source_date(row.date).strftime("%m/%Y")
    line_by_month[month] += row.nbr
    if row.state == ORDER_STATES["Hoàn tất"]:
        sold_by_month[month] += row.price_total
        sold_by_team[row.team_id.name] += row.price_total
confirm(sum(line_by_month.values()) == 90 and len(orders) == 72, "Sales 72 đơn và 90 dòng")
confirm(sum(sold_by_month.values()) == REVENUE, "Sales doanh thu thành công")
confirm(dict(sold_by_team) == {team: amounts[1] for team, amounts in TEAMS.items()}, "Sales theo team")
for month, _, _, lines, revenue, lead_count in rows:
    actual = (line_by_month[month], sold_by_month[month], lead_by_month[month])
    for value, expected in zip(actual, (lines, revenue, lead_count)):
        confirm(expected is None or value == expected, f"kỳ {month} lệch cache workbook")
    print(f"{month} — {actual[0]} dòng, {actual[1]:,.0f} VND, {actual[2]} lead.")
print(f"CRM: {len(leads)} lead, {won} Won, {lost} Lost, {won / len(leads):.0%} chuyển đổi. Nguồn: {dict(source_totals)}.")
print(f"Sales: {len(orders)} đơn, {sum(line_by_month.values())} dòng, {sum(sold_by_month.values()):,.0f} VND.")
