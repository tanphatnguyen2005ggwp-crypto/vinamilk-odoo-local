"""Đối soát toàn diện Giai đoạn 2 (A4.9.1, A4.9.2, A4.10 và cấu hình use_leads)."""

import math

from project import CUSTOM_ADDON, CUSTOM_ADDONS, REPORTING_ADDON
from readback import confirm


company = env.ref("base.main_company")

# 1. Xác minh cả 2 module tùy chỉnh đều đã cài đặt
installed = env["ir.module.module"].search([
    ("name", "in", list(CUSTOM_ADDONS)),
    ("state", "=", "installed"),
])
confirm(
    set(installed.mapped("name")) == set(CUSTOM_ADDONS),
    f"Thiếu module cài đặt: {set(CUSTOM_ADDONS) - set(installed.mapped('name'))}",
)

# 2. Xác minh các Sales Team đang hoạt động đều đã bật use_leads
active_teams = env["crm.team"].search([
    ("active", "=", True),
    ("use_opportunities", "=", True),
    "|", ("company_id", "=", False), ("company_id", "=", company.id),
])
confirm(len(active_teams) >= 3, "Số lượng Sales Team hoạt động")
confirm(all(active_teams.mapped("use_leads")), "Tất cả Sales Team hoạt động phải bật use_leads")

# 3. Xác minh chính sách SLA mặc định và kỳ phân tích chu kỳ mua lại
sla_policy = env.ref(f"{CUSTOM_ADDON}.sla_policy_default")
confirm(sla_policy.exists() and sla_policy.active, "Chính sách SLA mặc định")

care_analysis = env.ref(f"{CUSTOM_ADDON}.care_analysis_source_2026")
confirm(care_analysis.state == "done" and len(care_analysis.line_ids) > 0, "Kỳ phân tích chu kỳ mua lại nguồn")

# 4. Xác minh kỳ báo cáo quản trị đa chiều (Module Reporting A4.9.2) khớp 100% số liệu gốc
decision_report = env.ref(f"{REPORTING_ADDON}.decision_report_source_2026")
confirm(decision_report.state == "done", "Trạng thái báo cáo quản trị nguồn")
for field, expected in (
    ("total_revenue", 58765000),
    ("total_cogs", 43136000),
    ("total_service_cost", 1212000),
    ("total_unallocated_cost", 0),
    ("total_contribution", 14417000),
    ("total_leads", 25),
    ("total_tickets", 14),
):
    confirm(
        math.isclose(decision_report[field], expected, abs_tol=0.5),
        f"Báo cáo quản trị lệch {field}: {decision_report[field]} != {expected}",
    )

kinds = set(decision_report.line_ids.mapped("kind"))
confirm(
    kinds == {"lead_source", "customer_value", "service_quality", "repurchase"},
    f"Thiếu màn hình báo cáo quản trị: {kinds}",
)

print(
    f"Stage 2 đạt 100%: Modules={sorted(installed.mapped('name'))}; "
    f"Sales Teams use_leads={len(active_teams)}/{len(active_teams)}; "
    f"SLA policy={sla_policy.name}; "
    f"Care analysis={len(care_analysis.line_ids)} dòng; "
    f"Decision report={len(decision_report.line_ids)} dòng (4 màn hình khớp 58.765.000 / 14.417.000 VND, 25 lead, 14 ticket).",
    flush=True,
)
