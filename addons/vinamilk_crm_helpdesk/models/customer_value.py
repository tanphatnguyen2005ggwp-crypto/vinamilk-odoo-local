import calendar
import math
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


def calendar_months(start, end):
    months = 0.0
    current = start
    while current <= end:
        days = calendar.monthrange(current.year, current.month)[1]
        stop = min(end, date(current.year, current.month, days))
        months += ((stop - current).days + 1) / days
        current = stop + timedelta(days=1)
    return months


class CustomerValueAnalysis(models.Model):
    _name = "vinamilk.value.analysis"
    _description = "Phân tích đóng góp và giá trị khách hàng"
    _order = "date_to desc, id desc"
    _check_company_auto = True

    name = fields.Char("Kỳ phân tích", required=True, default="Phân tích giá trị khách hàng")
    company_id = fields.Many2one(
        "res.company", string="Công ty", required=True, default=lambda self: self.env.company, index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    date_from = fields.Date("Từ ngày", required=True, default=lambda self: date(2026, 6, 1))
    date_to = fields.Date("Đến hết ngày", required=True, default=lambda self: date(2026, 11, 30))
    observed_months = fields.Float(
        "Số tháng quan sát", compute="_compute_months", store=True, digits=(16, 6),
        help="Tổng tỷ phần ngày của từng tháng. Kỳ 01/06–30/11 gồm đúng sáu tháng.",
    )
    partner_ids = fields.Many2many("res.partner", string="Khách hàng cần phân tích", check_company=True)
    horizon_months = fields.Integer("Kỳ hạn dự báo (tháng)", required=True, default=12)
    monthly_retention = fields.Float(
        "Tỷ lệ duy trì mỗi tháng", required=True, default=0.95,
        help="Giả định 0–1, ví dụ 0,95 tương ứng 95%. Cần doanh nghiệp xác nhận.",
    )
    annual_discount_rate = fields.Float(
        "Tỷ lệ chiết khấu năm", required=True, default=0.10,
        help="Giả định 0,10 tương ứng 10%/năm. Đây là đầu vào dự báo.",
    )
    state = fields.Selection(
        [("draft", "Nháp"), ("done", "Đã tính")], string="Trạng thái", default="draft", required=True, readonly=True,
    )
    calculated_at = fields.Datetime("Thời điểm tính", readonly=True)
    line_ids = fields.One2many("vinamilk.value.line", "analysis_id", string="Kết quả theo khách")
    total_revenue = fields.Monetary("Doanh thu đơn xác nhận", compute="_compute_totals", store=True)
    total_cogs = fields.Monetary("Giá vốn ước tính", compute="_compute_totals", store=True)
    total_service_cost = fields.Monetary("Chi phí phục vụ", compute="_compute_totals", store=True)
    total_contribution = fields.Monetary("Đóng góp ròng ước tính", compute="_compute_totals", store=True)
    total_forecast = fields.Monetary("CLV dự kiến trong kỳ hạn", compute="_compute_totals", store=True)
    source_notes = fields.Text("Cơ sở tính và giả định", readonly=True)

    @api.depends("date_from", "date_to")
    def _compute_months(self):
        for report in self:
            report.observed_months = (
                calendar_months(report.date_from, report.date_to)
                if report.date_from and report.date_to and report.date_to >= report.date_from else 0
            )

    @api.depends(
        "line_ids.revenue", "line_ids.cogs", "line_ids.service_cost",
        "line_ids.contribution", "line_ids.clv_forecast",
    )
    def _compute_totals(self):
        for report in self:
            for target, source in (
                ("total_revenue", "revenue"), ("total_cogs", "cogs"),
                ("total_service_cost", "service_cost"), ("total_contribution", "contribution"),
                ("total_forecast", "clv_forecast"),
            ):
                report[target] = sum(report.line_ids.mapped(source))

    @api.constrains("date_from", "date_to", "horizon_months", "monthly_retention", "annual_discount_rate")
    def _check_assumptions(self):
        for report in self:
            if report.date_from > report.date_to:
                raise ValidationError("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
            if not 1 <= report.horizon_months <= 120:
                raise ValidationError("Kỳ hạn dự báo phải từ 1 đến 120 tháng.")
            if not math.isfinite(report.monthly_retention) or not 0 <= report.monthly_retention <= 1:
                raise ValidationError("Tỷ lệ duy trì phải là số từ 0 đến 1.")
            if not math.isfinite(report.annual_discount_rate) or report.annual_discount_rate < 0:
                raise ValidationError("Tỷ lệ chiết khấu năm phải hữu hạn và không âm.")

    def write(self, values):
        inputs = {
            "company_id", "date_from", "date_to", "partner_ids", "horizon_months",
            "monthly_retention", "annual_discount_rate",
        }
        if inputs.intersection(values) and any(report.state == "done" for report in self):
            raise UserError("Đưa kỳ phân tích về Nháp trước khi thay đổi đầu vào.")
        return super().write(values)

    def _check_manager(self):
        if not self.env.su and not self.env.user.has_group("vinamilk_crm_helpdesk.group_value_manager"):
            raise AccessError("Cần quyền quản lý giá trị khách hàng để tính báo cáo.")
        self.check_access("write")
        if any(report.company_id not in self.env.companies for report in self):
            raise AccessError("Kỳ phân tích phải thuộc công ty đang được phép truy cập.")

    def action_draft(self):
        self._check_manager()
        self.write({"state": "draft"})
        return True

    def action_compute(self):
        self._check_manager()
        for report in self:
            # Serialize recalculations of the same period and replace its result atomically.
            self.env.cr.execute("SELECT id FROM vinamilk_value_analysis WHERE id=%s FOR UPDATE", (report.id,))
            report._calculate()
        return True

    def _calculate(self):
        self.ensure_one()
        self._check_assumptions()
        zone = ZoneInfo("Asia/Ho_Chi_Minh")
        start = datetime.combine(self.date_from, time.min, zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        end = datetime.combine(self.date_to + timedelta(days=1), time.min, zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        order_domain = [
            ("company_id", "=", self.company_id.id), ("state", "in", ["sale", "done"]),
            ("date_order", ">=", start), ("date_order", "<", end),
        ]
        cost_domain = [
            ("company_id", "=", self.company_id.id), ("state", "=", "done"),
            ("date", ">=", self.date_from), ("date", "<=", self.date_to),
        ]
        if self.partner_ids:
            order_domain.append(("partner_id", "in", self.partner_ids.ids))
            cost_domain.append(("partner_id", "in", self.partner_ids.ids))
        orders = self.env["sale.order"].search(order_domain)
        costs = self.env["vinamilk.service.cost"].search(cost_domain)
        sale_lines = orders.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        sale_lines._ensure_value_costs()
        snapshots = self.env["vinamilk.sale.cost"].search([("line_id", "in", sale_lines.ids)])
        by_line = {snapshot.line_id.id: snapshot for snapshot in snapshots}
        if set(by_line) != set(sale_lines.ids):
            raise ValidationError("Thiếu giá vốn chốt cho một hoặc nhiều dòng đơn.")
        buckets = defaultdict(lambda: {
            "orders": set(), "costs": [], "revenue": 0.0, "cogs": 0.0,
            "service_cost": 0.0, "labor_cost": 0.0, "direct_cost": 0.0,
            "recovery_cost": 0.0, "legacy_cost": 0.0,
        })
        for order in orders:
            buckets[order.partner_id.id]["orders"].add(order.id)
        for line in sale_lines:
            snapshot = by_line[line.id]
            if snapshot.product_id != line.product_id or snapshot.uom_id != line.product_uom:
                raise ValidationError("Giá vốn chốt không khớp sản phẩm hoặc đơn vị tính trên đơn.")
            bucket = buckets[line.order_id.partner_id.id]
            day = fields.Datetime.context_timestamp(line.order_id.with_context(tz="Asia/Ho_Chi_Minh"), line.order_id.date_order).date()
            bucket["revenue"] += line.currency_id._convert(
                line.price_subtotal, self.currency_id, self.company_id, day,
            )
            bucket["cogs"] += self.currency_id.round(line.product_uom_qty * snapshot.unit_cost)
        for cost in costs:
            bucket = buckets[cost.partner_id.id]
            bucket["costs"].append(cost.id)
            for field in ("total_cost", "labor_cost", "direct_cost", "recovery_cost"):
                target = "service_cost" if field == "total_cost" else field
                bucket[target] += cost[field]
            if cost.costing_basis == "legacy_total":
                bucket["legacy_cost"] += cost.recorded_total
        partners = self.partner_ids or self.env["res.partner"].search([
            "|", ("customer_rank", ">", 0), ("id", "in", list(buckets)),
            "|", ("company_id", "=", False),
            ("company_id", "=", self.company_id.id),
        ])
        values = []
        discount_factor = sum(
            self.monthly_retention ** month
            * math.exp(-math.log1p(self.annual_discount_rate) * month / 12)
            for month in range(1, self.horizon_months + 1)
        )
        for partner in partners:
            bucket = buckets[partner.id]
            count = len(bucket["orders"])
            contribution = self.currency_id.round(bucket["revenue"] - bucket["cogs"] - bucket["service_cost"])
            forecast = self.currency_id.round(contribution / self.observed_months * discount_factor) if count else 0
            reason = "Giá vốn ước tính theo giá sản phẩm chốt; doanh thu theo đơn xác nhận."
            if not count:
                reason += " Chưa có đơn xác nhận trong kỳ; chi phí/đơn và CLV chưa đủ cơ sở tính."
            elif contribution < 0:
                reason += " Đóng góp âm: rà soát biên bán hàng, chi phí phục vụ và bù đắp."
            else:
                reason += " Đối chiếu nhu cầu mua lại và mức phục vụ với giá trị đóng góp."
            values.append({
                "analysis_id": self.id, "partner_id": partner.id, "order_count": count,
                **{key: bucket[key] for key in (
                    "revenue", "cogs", "service_cost", "labor_cost", "direct_cost",
                    "recovery_cost", "legacy_cost",
                )},
                "contribution": contribution,
                "workbook_net": self.currency_id.round(bucket["revenue"] - bucket["service_cost"]),
                "cost_per_order": self.currency_id.round(bucket["service_cost"] / count) if count else 0,
                "monthly_frequency": count / self.observed_months,
                "average_order_value": self.currency_id.round(bucket["revenue"] / count) if count else 0,
                "contribution_per_order": self.currency_id.round(contribution / count) if count else 0,
                "clv_forecast": forecast, "forecast_status": "ready" if count else "insufficient",
                "reason": reason, "order_ids": [Command.set(sorted(bucket["orders"]))],
                "cost_ids": [Command.set(bucket["costs"])],
            })
        self.line_ids.unlink()
        self.env["vinamilk.value.line"].create(values)
        self.write({
            "state": "done", "calculated_at": fields.Datetime.now(),
            "source_notes": (
                "Kỳ theo ngày Việt Nam; doanh thu sau chiết khấu, chưa thuế trên đơn xác nhận. "
                "Giá vốn là ước tính chốt theo sản phẩm, không phải giá vốn sổ kế toán. "
                "Chỉ hoạt động Hoàn thành được tính. Tổng chi phí nguồn được tính một lần. "
                "CLV = đóng góp bình quân tháng × tổng [duy trì^tháng / (1+chiết khấu năm)^(tháng/12)]. "
                "Giả định duy trì và chiết khấu do người dùng chọn; kết quả là kịch bản trong kỳ hạn. "
                "Hủy đơn bị loại; hoàn tiền/bù đắp phát sinh cần được ghi nhận trong chi phí bù đắp."
            ),
        })

    def action_results(self):
        self.ensure_one()
        self.check_access("read")
        if self.state != "done":
            raise UserError("Tính kỳ phân tích trước khi mở kết quả.")
        action = self.env["ir.actions.actions"]._for_xml_id("vinamilk_crm_helpdesk.value_line_action")
        action["domain"] = [("analysis_id", "=", self.id)]
        return action


class CustomerValueLine(models.Model):
    _name = "vinamilk.value.line"
    _description = "Kết quả đóng góp và CLV theo khách hàng"
    _order = "contribution desc, id"
    _rec_name = "partner_id"
    _check_company_auto = True

    analysis_id = fields.Many2one("vinamilk.value.analysis", string="Kỳ phân tích", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", string="Khách hàng", required=True, check_company=True, index=True)
    company_id = fields.Many2one(related="analysis_id.company_id", string="Công ty", store=True, index=True)
    currency_id = fields.Many2one(related="analysis_id.currency_id", store=True)
    date_from = fields.Date(related="analysis_id.date_from", store=True)
    date_to = fields.Date(related="analysis_id.date_to", store=True)
    order_count = fields.Integer("Số đơn xác nhận")
    revenue = fields.Monetary("Doanh thu đơn xác nhận")
    cogs = fields.Monetary("Giá vốn ước tính")
    service_cost = fields.Monetary("Chi phí phục vụ")
    labor_cost = fields.Monetary("Chi phí thời gian ABC")
    direct_cost = fields.Monetary("Chi phí trực tiếp")
    recovery_cost = fields.Monetary("Chi phí bù đắp")
    legacy_cost = fields.Monetary("Chi phí trọn gói nguồn")
    contribution = fields.Monetary("Đóng góp ròng ước tính")
    workbook_net = fields.Monetary("Doanh thu trừ CSKH theo workbook")
    cost_per_order = fields.Monetary("Chi phí phục vụ/đơn")
    clv_forecast = fields.Monetary("CLV dự kiến trong kỳ hạn")
    forecast_status = fields.Selection(
        [("ready", "Có cơ sở lịch sử"), ("insufficient", "Chưa có đơn xác nhận")],
        string="Cơ sở dự báo", required=True,
    )
    reason = fields.Text("Diễn giải và gợi ý")
    monthly_frequency = fields.Float("Đơn/tháng quan sát", digits=(16, 4))
    average_order_value = fields.Monetary("Giá trị bình quân/đơn")
    contribution_per_order = fields.Monetary("Đóng góp bình quân/đơn")
    order_ids = fields.Many2many("sale.order", string="Đơn trong kỳ", check_company=True)
    cost_ids = fields.Many2many("vinamilk.service.cost", string="Hoạt động trong kỳ", check_company=True)

    _sql_constraints = [
        ("analysis_partner_unique", "unique(analysis_id,partner_id)", "Mỗi khách chỉ xuất hiện một lần trong một kỳ phân tích."),
    ]

    def action_orders(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Đơn trong kỳ", "res_model": "sale.order",
                "view_mode": "list,form", "domain": [("id", "in", self.order_ids.ids)]}

    def action_costs(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Chi phí trong kỳ", "res_model": "vinamilk.service.cost",
                "view_mode": "list,form", "domain": [("id", "in", self.cost_ids.ids)]}


class CustomerValuePartner(models.Model):
    _inherit = "res.partner"

    value_analysis_line_ids = fields.One2many(
        "vinamilk.value.line", "partner_id", string="Các kỳ đã phân tích",
        groups="vinamilk_crm_helpdesk.group_value_manager",
    )
    value_period_label = fields.Char("Kỳ phân tích đang hiển thị", compute="_compute_customer_value", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_order_count = fields.Integer(compute="_compute_customer_value", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_revenue = fields.Monetary("Doanh thu đơn xác nhận", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_cogs = fields.Monetary("Giá vốn ước tính", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_service_cost = fields.Monetary("Chi phí phục vụ", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_contribution = fields.Monetary("Đóng góp ròng ước tính", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_cost_per_order = fields.Monetary("Chi phí phục vụ/đơn", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_clv_forecast = fields.Monetary("CLV dự kiến trong kỳ hạn", compute="_compute_customer_value", currency_field="value_currency_id", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_forecast_status = fields.Char("Cơ sở dự báo", compute="_compute_customer_value", groups="vinamilk_crm_helpdesk.group_value_manager")
    value_currency_id = fields.Many2one("res.currency", compute="_compute_customer_value", groups="vinamilk_crm_helpdesk.group_value_manager")

    @api.depends(
        "value_analysis_line_ids.analysis_id.state", "value_analysis_line_ids.contribution",
        "value_analysis_line_ids.clv_forecast", "value_analysis_line_ids.service_cost",
        "value_analysis_line_ids.revenue", "value_analysis_line_ids.cogs",
        "value_analysis_line_ids.order_count",
    )
    @api.depends_context("company", "uid")
    def _compute_customer_value(self):
        rows = self.env["vinamilk.value.line"].search([
            ("partner_id", "in", self.ids), ("company_id", "=", self.env.company.id),
            ("analysis_id.state", "=", "done"),
        ], order="date_to desc, analysis_id desc, id desc")
        latest = {}
        for row in rows:
            latest.setdefault(row.partner_id.id, row)
        for partner in self:
            line = latest.get(partner.id)
            partner.value_currency_id = self.env.company.currency_id
            partner.value_period_label = (
                f"{line.date_from:%d/%m/%Y} – {line.date_to:%d/%m/%Y} · {line.analysis_id.name}"
                if line else "Chưa có kỳ phân tích. Bấm Phân tích khách hàng để tạo kỳ."
            )
            partner.value_order_count = line.order_count if line else 0
            for field, source in (
                ("value_revenue", "revenue"), ("value_cogs", "cogs"),
                ("value_service_cost", "service_cost"), ("value_contribution", "contribution"),
                ("value_cost_per_order", "cost_per_order"), ("value_clv_forecast", "clv_forecast"),
            ):
                partner[field] = line[source] if line else 0
            partner.value_forecast_status = (
                "Kịch bản dự báo theo giả định của kỳ phân tích" if line and line.order_count
                else "Chưa đủ lịch sử đơn xác nhận để dự báo"
            )

    def action_value_analysis(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Phân tích khách hàng",
                "res_model": "vinamilk.value.analysis", "view_mode": "form", "target": "current",
                "context": {"default_partner_ids": [Command.set(self.ids)], "default_name": "Giá trị · " + self.display_name}}

    def action_service_costs(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Chi phí phục vụ khách hàng",
                "res_model": "vinamilk.service.cost", "view_mode": "list,form",
                "domain": [("partner_id", "=", self.id)], "context": {"default_partner_id": self.id}}
