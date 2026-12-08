"""Đối soát phần chi phí và đóng góp của dữ liệu nguồn, chỉ đọc."""

import math

from project import XML_MODULE
from readback import confirm


company = env.ref("base.main_company")
costs = env["vinamilk.service.cost"].search([
    ("company_id", "=", company.id), ("source_code", "!=", False),
])
confirm(len(costs) == 36, "Số khoản chi phí nguồn")
confirm(sum(costs.mapped("duration_minutes")) == 453, "Tổng số phút nguồn")
confirm(sum(costs.mapped("total_cost")) == 1212000, "Tổng tiền nguồn")
confirm(all(cost.state == "done" and cost.costing_basis == "legacy_total" for cost in costs),
        "Trạng thái và cơ sở tính của khoản nguồn")
confirm(not any(costs.mapped("labor_cost")), "Khoản nguồn đã bị cộng thêm nhân sự")
confirm(not any(costs.mapped("direct_cost")) and not any(costs.mapped("recovery_cost")),
        "Khoản nguồn đã bị cộng thêm chi phí trực tiếp hoặc bù đắp")
refs = env["ir.model.data"].search([
    ("module", "=", XML_MODULE), ("model", "=", "sale.order.line"),
])
snapshots = env["vinamilk.sale.cost"].search([("line_id", "in", refs.mapped("res_id"))])
confirm(len(snapshots) == 90, "Giá vốn chốt của các dòng nguồn")
confirm(all(snapshot.cost_basis == "source_estimate" for snapshot in snapshots),
        "Giá vốn nguồn phải được đánh dấu là ước tính lịch sử")
report = env.ref("vinamilk_crm_helpdesk.value_analysis_source_2026")
confirm(report.state == "done" and len(report.line_ids) == 40,
        "Kỳ phân tích nguồn đã tính đủ 40 khách")
for field, expected in (
    ("total_revenue", 58765000), ("total_cogs", 43136000),
    ("total_service_cost", 1212000), ("total_contribution", 14417000),
):
    confirm(math.isclose(report[field], expected, abs_tol=0.5), f"{field}: {report[field]} != {expected}")
confirm(sum(report.line_ids.mapped("workbook_net")) == 57553000,
        "Tổng doanh thu trừ CSKH theo định nghĩa workbook")
confirm(report.observed_months == 6, "Số tháng quan sát của kỳ nguồn")
print(
    "Giá trị khách hàng đạt: 36 hoạt động, 453 phút, 1.212.000 VND; "
    "40 khách; doanh thu 58.765.000, giá vốn ước tính 43.136.000, "
    "đóng góp 14.417.000 VND. Định nghĩa workbook: 57.553.000 VND.",
    flush=True,
)
