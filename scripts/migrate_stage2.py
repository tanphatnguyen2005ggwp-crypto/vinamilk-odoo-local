"""Cấu hình bổ sung giai đoạn 2: bật use_leads, khởi tạo SLA, phân tích mua lại và báo cáo quản trị."""

from project import CUSTOM_ADDON, MEMBERS, REPORTING_ADDON


QUIET = dict(
    tracking_disable=True,
    mail_create_nosubscribe=True,
    mail_create_nolog=True,
    mail_notify_force_send=False,
    mail_auto_subscribe_no_notify=True,
)


def ensure_xmlid(env, module, name, model, create_fn):
    ref = env.ref(f"{module}.{name}", raise_if_not_found=False)
    if ref and ref.exists():
        return ref, False
    stale = env["ir.model.data"].search([("module", "=", module), ("name", "=", name)])
    if stale:
        stale.unlink()
    record = create_fn()
    env["ir.model.data"].create({
        "module": module,
        "name": name,
        "model": model,
        "res_id": record.id,
        "noupdate": True,
    })
    return record, True


def migrate(env):
    company = env.ref("base.main_company")
    env = env(context=dict(env.context, allowed_company_ids=[company.id], lang="en_US", **QUIET))
    company = company.with_env(env)

    # 1. Bật use_leads cho các Sales Team đang hoạt động có dùng cơ hội bán hàng
    active_teams = env["crm.team"].search([
        ("active", "=", True),
        ("use_opportunities", "=", True),
        "|", ("company_id", "=", False), ("company_id", "=", company.id),
    ])
    teams_updated = active_teams.filtered(lambda t: not t.use_leads)
    if teams_updated:
        teams_updated.write({"use_leads": True})

    # 2. Tạo chính sách SLA mặc định cho phục hồi dịch vụ
    manager_group = env.ref(f"{CUSTOM_ADDON}.group_value_manager")
    escalation_user = env["res.users"].search([
        ("login", "=", MEMBERS["Phát"]), ("active", "=", True),
    ], limit=1)
    if not escalation_user or manager_group not in escalation_user.groups_id:
        escalation_user = env["res.users"].search([
            ("active", "=", True),
            ("company_ids", "in", [company.id]),
            ("groups_id", "in", [manager_group.id]),
        ], limit=1)
    if not escalation_user:
        raise ValueError("Không tìm thấy tài khoản quản lý hợp lệ cho chính sách SLA.")

    calendar = company.resource_calendar_id or env["resource.calendar"].search([
        "|", ("company_id", "=", company.id), ("company_id", "=", False),
    ], limit=1)
    if not calendar:
        raise ValueError("Không tìm thấy lịch làm việc cho chính sách SLA.")

    policy, created_policy = ensure_xmlid(
        env, CUSTOM_ADDON, "sla_policy_default", "vinamilk.sla.policy",
        lambda: env["vinamilk.sla.policy"].create({
            "name": "Cam kết SLA tiêu chuẩn Vinamilk Shop · Minh họa",
            "company_id": company.id,
            "calendar_id": calendar.id,
            "response_hours": 4.0,
            "resolution_hours": 16.0,
            "reminder_hours": 1.0,
            "approval_limit": 100000.0,
            "escalation_user_id": escalation_user.id,
            "quality_threshold": 2,
            "quality_window_days": 30,
        }),
    )

    # 3. Khởi tạo kỳ đối soát chu kỳ và cơ hội mua lại 06-11/2026
    def build_care_analysis():
        analysis = env["vinamilk.care.analysis"].create({
            "name": "Đối soát chu kỳ và cơ hội mua lại 06–11/2026",
            "company_id": company.id,
            "date_from": "2026-06-01",
            "date_to": "2026-11-30",
            "min_orders": 3,
            "conversion_window_days": 30,
        })
        analysis.action_compute()
        return analysis

    care_analysis, created_care = ensure_xmlid(
        env, CUSTOM_ADDON, "care_analysis_source_2026", "vinamilk.care.analysis",
        build_care_analysis,
    )

    # 4. Khởi tạo kỳ báo cáo quản trị đa chiều 06-11/2026
    def build_decision_report():
        report = env["vinamilk.decision.report"].create({
            "name": "Báo cáo quản trị đa chiều 06–11/2026",
            "company_id": company.id,
            "date_from": "2026-06-01",
            "date_to": "2026-11-30",
        })
        report.action_compute()
        return report

    decision_report, created_report = ensure_xmlid(
        env, REPORTING_ADDON, "decision_report_source_2026", "vinamilk.decision.report",
        build_decision_report,
    )

    env.cr.commit()
    print(
        f"Stage 2 hoàn tất: Sales Teams use_leads={len(active_teams)} (mới bật {len(teams_updated)}); "
        f"SLA policy={policy.id} (mới={created_policy}); "
        f"Care analysis={len(care_analysis.line_ids)} dòng (mới={created_care}); "
        f"Decision report={len(decision_report.line_ids)} dòng (mới={created_report}).",
        flush=True,
    )


if "env" in globals():
    migrate(env)
