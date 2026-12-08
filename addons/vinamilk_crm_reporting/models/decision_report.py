"""Dated, auditable decision reports; read business sources without changing them."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


KINDS = [
    ("lead_source", "Hiệu quả nguồn lead"),
    ("customer_value", "Giá trị khách hàng và chi phí"),
    ("service_quality", "Chất lượng xử lý khiếu nại"),
    ("repurchase", "Cơ hội và kết quả mua lại"),
]
ZONE = ZoneInfo("Asia/Ho_Chi_Minh")


def local_day(value):
    return value.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZONE).date()


def month_start(value):
    return value.replace(day=1)


def utc_midnight(value):
    return datetime.combine(value, time.min, ZONE).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


class DecisionReport(models.Model):
    _name = "vinamilk.decision.report"
    _description = "Kỳ báo cáo quản trị CRM Vinamilk"
    _order = "date_to desc, id desc"
    _check_company_auto = True

    name = fields.Char("Kỳ báo cáo", required=True, default="Báo cáo quản trị Vinamilk Shop")
    company_id = fields.Many2one("res.company", string="Công ty", required=True,
                                 default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    date_from = fields.Date("Từ ngày", required=True, default=lambda self: date(2026, 6, 1))
    date_to = fields.Date("Đến hết ngày", required=True, default=lambda self: date(2026, 11, 30))
    team_id = fields.Many2one("crm.team", string="Nhóm Sales", check_company=True)
    user_id = fields.Many2one("res.users", string="Nhân viên", check_company=True,
                              help="Sales/nguồn lead: người bán hoặc phụ trách lead. Dịch vụ: người xử lý ticket. Mua lại: người phụ trách chăm sóc.")
    source_id = fields.Many2one("utm.source", string="Nguồn lead",
                                help="Chỉ phân bổ nguồn khi có liên kết cơ hội trên đơn; không suy từ cùng khách hàng.")
    channel_id = fields.Many2one("helpdesk.ticket.channel", string="Kênh tiếp nhận khiếu nại",
                                 help="Áp dụng cho màn hình chất lượng dịch vụ. Kênh Helpdesk không được suy thành kênh bán hàng.")
    state = fields.Selection([("draft", "Nháp"), ("done", "Đã tính")], string="Trạng thái",
                              default="draft", readonly=True, required=True)
    calculated_at = fields.Datetime("Thời điểm tính", readonly=True)
    line_ids = fields.One2many("vinamilk.decision.line", "report_id", string="Dữ liệu báo cáo")
    source_notes = fields.Text("Phạm vi và định nghĩa", readonly=True)
    total_revenue = fields.Monetary("Doanh thu đơn xác nhận", compute="_compute_totals")
    total_cogs = fields.Monetary("Giá vốn ước tính", compute="_compute_totals")
    total_service_cost = fields.Monetary("Chi phí phục vụ trong phạm vi", compute="_compute_totals")
    total_unallocated_cost = fields.Monetary("Chi phí chưa phân bổ theo bộ lọc", compute="_compute_totals")
    total_contribution = fields.Monetary("Đóng góp ròng ước tính", compute="_compute_totals")
    total_leads = fields.Integer("Lead/cơ hội trong kỳ", compute="_compute_totals")
    total_tickets = fields.Integer("Ticket tiếp nhận trong kỳ", compute="_compute_totals")
    total_returned_customers = fields.Integer("Khách có đơn mua lại được liên kết", compute="_compute_totals")

    @api.depends("line_ids.revenue", "line_ids.cogs", "line_ids.service_cost",
                 "line_ids.unallocated_cost", "line_ids.contribution", "line_ids.lead_count",
                 "line_ids.ticket_count", "line_ids.care_ids.conversion_order_id")
    def _compute_totals(self):
        for report in self:
            customers = report.line_ids.filtered(lambda row: row.kind == "customer_value")
            report.total_revenue = sum(customers.mapped("revenue"))
            report.total_cogs = sum(customers.mapped("cogs"))
            report.total_service_cost = sum(customers.mapped("service_cost"))
            report.total_unallocated_cost = sum(customers.mapped("unallocated_cost"))
            report.total_contribution = sum(customers.mapped("contribution"))
            report.total_leads = sum(report.line_ids.filtered(lambda row: row.kind == "lead_source").mapped("lead_count"))
            report.total_tickets = sum(report.line_ids.filtered(lambda row: row.kind == "service_quality").mapped("ticket_count"))
            converted = report.line_ids.filtered(lambda row: row.kind == "repurchase").order_ids
            report.total_returned_customers = len(converted.partner_id)

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for report in self:
            if report.date_from > report.date_to:
                raise ValidationError("Ngày đầu kỳ phải trước hoặc bằng ngày cuối kỳ.")

    def write(self, values):
        if {"company_id", "date_from", "date_to", "team_id", "user_id", "source_id", "channel_id"}.intersection(values):
            if any(report.state == "done" for report in self):
                raise UserError("Đưa kỳ báo cáo về Nháp trước khi thay đổi bộ lọc.")
        return super().write(values)

    def _check_manager(self):
        if not self.env.su and not self.env.user.has_group("vinamilk_crm_helpdesk.group_value_manager"):
            raise AccessError("Báo cáo quản trị cần quyền quản lý chi phí và giá trị khách hàng.")
        self.check_access("write")
        if self.company_id - self.env.companies:
            raise AccessError("Công ty báo cáo nằm ngoài phạm vi được phép.")

    def action_draft(self):
        self._check_manager()
        self.write({"state": "draft"})
        return True

    def action_compute(self):
        self._check_manager()
        for report in self:
            report._check_dates()
            self.env.cr.execute("SELECT id FROM vinamilk_decision_report WHERE id=%s FOR UPDATE", (report.id,))
            report._calculate()
        return True

    def _window(self):
        self.ensure_one()
        return utc_midnight(self.date_from), utc_midnight(self.date_to + timedelta(days=1))

    def _order_matches(self, order):
        return (order.company_id == self.company_id
                and (not self.team_id or order.team_id == self.team_id)
                and (not self.user_id or order.user_id == self.user_id)
                and (not self.source_id or order.opportunity_id.source_id == self.source_id))

    def _orders(self):
        start, end = self._window()
        domain = [("company_id", "=", self.company_id.id), ("state", "in", ["sale", "done"]),
                  ("date_order", ">=", start), ("date_order", "<", end)]
        if self.team_id:
            domain.append(("team_id", "=", self.team_id.id))
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        if self.source_id:
            domain.append(("opportunity_id.source_id", "=", self.source_id.id))
        return self.env["sale.order"].search(domain)

    def _order_amounts(self, orders):
        lines = orders.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        lines._ensure_value_costs()
        snapshots = self.env["vinamilk.sale.cost"].search([("line_id", "in", lines.ids)])
        costs = {snapshot.line_id.id: snapshot for snapshot in snapshots}
        result = defaultdict(lambda: [0.0, 0.0])
        for line in lines:
            snapshot = costs.get(line.id)
            if not snapshot or snapshot.product_id != line.product_id or snapshot.uom_id != line.product_uom:
                raise ValidationError("Thiếu giá vốn chốt khớp sản phẩm/đơn vị tính của dòng đơn.")
            result[line.order_id.id][0] += line.currency_id._convert(
                line.price_subtotal, self.currency_id, self.company_id, local_day(line.order_id.date_order))
            result[line.order_id.id][1] += self.currency_id.round(line.product_uom_qty * snapshot.unit_cost)
        return result

    def _bucket(self, rows, kind, month, partner=False, source=False, team=False,
                user=False, channel=False, category=False, product_category=False, allocation="included"):
        key = (kind, month, partner, source, team, user, channel, category, product_category, allocation)
        if key not in rows:
            rows[key] = {
                "report_id": self.id, "kind": kind, "month": month, "partner_id": partner,
                "source_id": source, "team_id": team, "user_id": user, "channel_id": channel,
                "category_id": category, "product_category_id": product_category,
                "allocation": allocation, "lead_ids": set(), "order_ids": set(), "cost_ids": set(),
                "ticket_ids": set(), "case_ids": set(), "compensation_ids": set(), "care_ids": set(),
            }
        return rows[key]

    @staticmethod
    def _add(bucket, field, value=1):
        bucket[field] = bucket.get(field, 0) + value

    def _lead_report(self, rows, orders, order_amounts):
        start, end = self._window()
        domain = [("company_id", "in", [False, self.company_id.id]),
                  "|", "&", ("date_open", ">=", start), ("date_open", "<", end),
                  "&", ("date_open", "=", False), "&", ("create_date", ">=", start), ("create_date", "<", end)]
        if self.team_id:
            domain.append(("team_id", "=", self.team_id.id))
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        if self.source_id:
            domain.append(("source_id", "=", self.source_id.id))
        leads = self.env["crm.lead"].with_context(active_test=False).search(domain)
        for lead in leads:
            day = local_day(lead.date_open or lead.create_date)
            bucket = self._bucket(rows, "lead_source", month_start(day), source=lead.source_id.id,
                                  team=lead.team_id.id, user=lead.user_id.id)
            bucket["lead_ids"].add(lead.id)
            self._add(bucket, "lead_count")
            if lead.stage_id.is_won:
                self._add(bucket, "won_count")
            elif not lead.active and lead.lost_reason_id:
                self._add(bucket, "lost_count")
        for order in orders:
            source = order.opportunity_id.source_id
            unlinked = not order.opportunity_id
            bucket = self._bucket(rows, "lead_source", month_start(local_day(order.date_order)),
                                  source=source.id, team=order.team_id.id, user=order.user_id.id,
                                  allocation="unattributed" if unlinked else "included")
            bucket["order_ids"].add(order.id)
            self._add(bucket, "order_count")
            self._add(bucket, "revenue", order_amounts[order.id][0])
            bucket["explanation"] = ("Doanh thu theo ngày đơn trong kỳ; chưa có liên kết cơ hội nên chưa phân bổ nguồn."
                                     if unlinked else "Nguồn doanh thu lấy từ cơ hội được liên kết trực tiếp trên đơn. Tỷ lệ thắng dùng lead/cơ hội tiếp nhận trong kỳ.")

    def _customer_report(self, rows, orders, order_amounts):
        for order in orders:
            bucket = self._bucket(rows, "customer_value", month_start(local_day(order.date_order)),
                                  partner=order.partner_id.id, source=order.opportunity_id.source_id.id,
                                  team=order.team_id.id, user=order.user_id.id)
            bucket["order_ids"].add(order.id)
            self._add(bucket, "order_count")
            self._add(bucket, "revenue", order_amounts[order.id][0])
            self._add(bucket, "cogs", order_amounts[order.id][1])
        filtered = bool(self.team_id or self.user_id or self.source_id)
        costs = self.env["vinamilk.service.cost"].search([
            ("company_id", "=", self.company_id.id), ("state", "=", "done"),
            ("date", ">=", self.date_from), ("date", "<=", self.date_to),
        ])
        for cost in costs:
            order = cost.order_id
            if order and not self._order_matches(order):
                continue
            unknown = filtered and not order
            bucket = self._bucket(rows, "customer_value", month_start(cost.date), partner=cost.partner_id.id,
                                  source=order.opportunity_id.source_id.id if order else False,
                                  team=order.team_id.id if order else False, user=order.user_id.id if order else False,
                                  allocation="unallocated" if unknown else "included")
            bucket["cost_ids"].add(cost.id)
            self._add(bucket, "unallocated_cost" if unknown else "service_cost", cost.total_cost)
            if unknown:
                bucket["explanation"] = "Khoản chi chưa gắn đơn: chưa xác định thuộc nhóm Sales/nhân viên bán/nguồn nào. Hiển thị riêng, chưa trừ vào đóng góp của phạm vi được chọn."
        for bucket in rows.values():
            if bucket["kind"] == "customer_value":
                bucket["contribution"] = self.currency_id.round(bucket.get("revenue", 0) - bucket.get("cogs", 0) - bucket.get("service_cost", 0))

    def _service_report(self, rows):
        start, end = self._window()
        domain = [("company_id", "=", self.company_id.id),
                  ("vinamilk_received_at", ">=", start), ("vinamilk_received_at", "<", end)]
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        if self.channel_id:
            domain.append(("channel_id", "=", self.channel_id.id))
        if self.team_id:
            domain.append(("sale_order_ids.team_id", "=", self.team_id.id))
        if self.source_id:
            domain.append(("sale_order_ids.opportunity_id.source_id", "=", self.source_id.id))
        tickets = self.env["helpdesk.ticket"].with_context(active_test=False).search(domain)
        cases = self.env["vinamilk.recovery.case"].search([("ticket_id", "in", tickets.ids)])
        by_ticket = {case.ticket_id.id: case for case in cases}
        compensations = self.env["vinamilk.recovery.compensation"].search([
            ("case_id", "in", cases.ids), ("state", "=", "executed"),
        ])
        compensation_map = defaultdict(list)
        for compensation in compensations:
            if compensation.cost_id and self.date_from <= compensation.cost_id.date <= self.date_to:
                compensation_map[compensation.case_id.id].append(compensation)
        cutoff = end - timedelta(microseconds=1)
        for ticket in tickets:
            bucket = self._bucket(rows, "service_quality", month_start(local_day(ticket.vinamilk_received_at)),
                                  user=ticket.user_id.id, channel=ticket.channel_id.id,
                                  category=ticket.category_id.id)
            bucket["ticket_ids"].add(ticket.id)
            self._add(bucket, "ticket_count")
            self._add(bucket, "closed_count", int(bool(ticket.closed)))
            case = by_ticket.get(ticket.id)
            if not case:
                self._add(bucket, "sla_unknown_count")
                continue
            bucket["case_ids"].add(case.id)
            first = case.first_response_at if case.first_response_at and case.first_response_at <= cutoff else False
            resolved = case.resolved_at if case.resolved_at and case.resolved_at <= cutoff else False
            if case.monitoring_enabled and case.response_due and case.resolution_due:
                self._add(bucket, "sla_known_count")
                if first:
                    self._add(bucket, "response_observed_count")
                    self._add(bucket, "response_on_time_count", int(first <= case.response_due))
                    self._add(bucket, "response_hours_sum", max(0, (first - case.received_at).total_seconds() / 3600))
                elif case.response_due <= cutoff:
                    self._add(bucket, "response_overdue_count")
                if resolved:
                    self._add(bucket, "resolution_observed_count")
                    self._add(bucket, "resolution_on_time_count", int(resolved <= case.resolution_due))
                    self._add(bucket, "resolution_hours_sum", max(0, (resolved - case.received_at).total_seconds() / 3600))
                elif case.resolution_due <= cutoff:
                    self._add(bucket, "resolution_overdue_count")
            else:
                self._add(bucket, "sla_unknown_count")
            if case.satisfaction_score and case.feedback_at and case.feedback_at <= cutoff:
                self._add(bucket, "satisfaction_count")
                self._add(bucket, "satisfaction_sum", case.satisfaction_score)
                self._add(bucket, "satisfied_count", int(case.satisfaction_score >= 4))
            for compensation in compensation_map[case.id]:
                bucket["compensation_ids"].add(compensation.id)
                bucket["cost_ids"].add(compensation.cost_id.id)
                self._add(bucket, "recovery_cost", compensation.cost_id.recovery_cost)

    def _care_report(self, rows):
        start, end = self._window()
        domain = [("company_id", "=", self.company_id.id), ("analysis_id.date_to", "<=", self.date_to)]
        if self.user_id:
            domain.append(("owner_id", "=", self.user_id.id))
        recommendations = self.env["vinamilk.care.recommendation"].search(domain, order="analysis_id desc, id desc")
        # Pick the most recent dated snapshot per customer/category, not every
        # historical calculation of the same recommendation.
        latest = {}
        for rec in sorted(recommendations, key=lambda row: (row.analysis_id.date_to, row.analysis_id.id, row.id), reverse=True):
            latest.setdefault((rec.partner_id.id, rec.category_id.id), rec)
        for rec in latest.values():
            history_orders = self.env["sale.order"].search([
                ("company_id", "=", self.company_id.id), ("partner_id", "=", rec.partner_id.id),
                ("state", "in", ["sale", "done"]), ("date_order", "<", end),
            ])
            if (self.team_id or self.source_id) and not history_orders.filtered(
                    lambda order: (not self.team_id or order.team_id == self.team_id)
                    and (not self.source_id or order.opportunity_id.source_id == self.source_id)):
                continue
            day = rec.expected_date or self.date_to
            if day > self.date_to and not (rec.contacted_at and start <= rec.contacted_at < end):
                continue
            bucket = self._bucket(rows, "repurchase", month_start(max(self.date_from, day)),
                                  partner=rec.partner_id.id, user=rec.owner_id.id,
                                  product_category=rec.category_id.id)
            bucket["care_ids"].add(rec.id)
            self._add(bucket, "recommendation_count")
            due = bool(rec.expected_date and rec.expected_date <= self.date_to)
            self._add(bucket, "due_count", int(due))
            self._add(bucket, "blocked_count", int(rec.state == "blocked"))
            self._add(bucket, "insufficient_count", int(rec.state == "insufficient"))
            contacted = bool(rec.contacted_at and start <= rec.contacted_at < end)
            self._add(bucket, "contacted_count", int(contacted))
            order = rec.conversion_order_id
            converted = (contacted and order and order.state in ("sale", "done")
                         and start <= order.date_order < end and order.date_order > rec.contacted_at)
            if converted:
                bucket["order_ids"].add(order.id)
                self._add(bucket, "converted_count")
                amount = order.currency_id._convert(order.amount_untaxed, self.currency_id,
                                                     self.company_id, local_day(order.date_order))
                self._add(bucket, "revenue", amount)
                linked_costs = self.env["vinamilk.service.cost"].search([
                    ("company_id", "=", self.company_id.id), ("order_id", "=", order.id),
                    ("state", "=", "done"), ("date", ">=", self.date_from), ("date", "<=", self.date_to),
                ])
                bucket["cost_ids"].update(linked_costs.ids)
                self._add(bucket, "service_cost", sum(linked_costs.mapped("total_cost")))
            bucket["explanation"] = "Kết quả mua lại được nhân viên liên kết với đơn thực tế sau liên hệ; không khẳng định quan hệ nhân quả. Chi phí chỉ gồm khoản hoàn thành gắn trực tiếp với đơn mua lại."

    def _calculate(self):
        self.ensure_one()
        rows = {}
        orders = self._orders()
        amounts = self._order_amounts(orders)
        self._lead_report(rows, orders, amounts)
        self._customer_report(rows, orders, amounts)
        self._service_report(rows)
        self._care_report(rows)
        values = []
        relations = ("lead_ids", "order_ids", "cost_ids", "ticket_ids", "case_ids", "compensation_ids", "care_ids")
        for bucket in rows.values():
            for relation in relations:
                bucket[relation] = [Command.set(sorted(bucket[relation]))]
            values.append(bucket)
        self.line_ids.unlink()
        self.env["vinamilk.decision.line"].create(values)
        self.write({"state": "done", "calculated_at": fields.Datetime.now(), "source_notes": (
            "Kỳ tính theo ngày Việt Nam. Mỗi màn hình được mở riêng cho đúng kỳ và loại báo cáo. "
            "Nguồn lead tính theo ngày phân công, hoặc ngày tạo nếu chưa phân công; bao gồm hồ sơ Mất đã lưu trữ. "
            "Doanh thu là giá trị đơn xác nhận sau giảm giá, chưa thuế, theo ngày đơn; chưa phải tiền đã thu. "
            "Doanh thu nguồn lead chỉ phân bổ qua liên kết cơ hội trên đơn; đơn không liên kết hiển thị riêng. "
            "Giá vốn là ước tính chốt theo dòng sản phẩm. Chi phí hoàn thành lấy theo ngày hoạt động. "
            "Khi lọc Sales, chi phí chưa gắn đơn hiển thị riêng là chưa phân bổ và chưa trừ vào đóng góp phạm vi. "
            "Nhân viên là người bán/phụ trách lead ở màn hình bán hàng; người xử lý ticket ở dịch vụ; chủ hoạt động ở mua lại. "
            "Kênh tiếp nhận khiếu nại chỉ lọc màn hình dịch vụ. Nhóm Sales/nguồn ở dịch vụ cần đơn liên kết trực tiếp. "
            "Ticket tính theo ngày tiếp nhận, trạng thái đóng hiện tại; SLA và hài lòng chỉ dùng mốc ghi nhận thực tế đến cuối kỳ, dữ liệu lịch sử thiếu mốc được đánh dấu chưa đo. "
            "Thời gian phản hồi/giải quyết bình quân là giờ trôi qua; hạn SLA được tính theo lịch làm việc riêng của hồ sơ. "
            "Mua lại chọn lần phân tích gần nhất đến ngày chốt cho mỗi khách/nhóm sản phẩm. Bộ lọc Sales/nguồn chọn khách có lịch sử đơn khớp, không gán nguyên nhân cho việc mua lại. "
            "Tỷ lệ không được cộng trong Pivot; cần dùng tử số/mẫu số để tính trên phạm vi gộp. Chi phí thu hút chưa có nguồn nên chưa tính ROI/CAC."
        )})

    def _open_kind(self, kind):
        self.ensure_one()
        self.check_access("read")
        if self.state != "done":
            raise UserError("Tính báo cáo trước khi mở màn hình kết quả.")
        action = self.env["ir.actions.actions"]._for_xml_id("vinamilk_crm_reporting.decision_line_" + kind + "_action")
        action["domain"] = [("report_id", "=", self.id), ("kind", "=", kind)]
        return action

    def action_lead_source(self):
        return self._open_kind("lead_source")

    def action_customer_value(self):
        return self._open_kind("customer_value")

    def action_service_quality(self):
        return self._open_kind("service_quality")

    def action_repurchase(self):
        return self._open_kind("repurchase")


class DecisionLine(models.Model):
    _name = "vinamilk.decision.line"
    _description = "Dòng báo cáo quản trị có nguồn đối soát"
    _order = "month desc, kind, id"
    _check_company_auto = True

    report_id = fields.Many2one("vinamilk.decision.report", string="Kỳ báo cáo", required=True,
                                ondelete="cascade", index=True)
    company_id = fields.Many2one(related="report_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="report_id.currency_id", store=True)
    kind = fields.Selection(KINDS, string="Màn hình", required=True, index=True)
    month = fields.Date("Tháng", required=True, index=True)
    partner_id = fields.Many2one("res.partner", string="Khách hàng", check_company=True)
    source_id = fields.Many2one("utm.source", string="Nguồn lead")
    team_id = fields.Many2one("crm.team", string="Nhóm Sales", check_company=True)
    user_id = fields.Many2one("res.users", string="Nhân viên", check_company=True)
    channel_id = fields.Many2one("helpdesk.ticket.channel", string="Kênh khiếu nại")
    category_id = fields.Many2one("helpdesk.ticket.category", string="Loại khiếu nại")
    product_category_id = fields.Many2one("product.category", string="Nhóm sản phẩm")
    allocation = fields.Selection([("included", "Trong phạm vi"),
                                    ("unallocated", "Chi phí chưa phân bổ"),
                                    ("unattributed", "Đơn chưa liên kết nguồn lead")],
                                   string="Căn cứ phân bổ", default="included", required=True)
    explanation = fields.Text("Diễn giải")
    lead_count = fields.Integer("Lead/cơ hội")
    won_count = fields.Integer("Đạt")
    lost_count = fields.Integer("Mất")
    order_count = fields.Integer("Đơn xác nhận")
    revenue = fields.Monetary("Doanh thu đơn xác nhận")
    cogs = fields.Monetary("Giá vốn ước tính")
    service_cost = fields.Monetary("Chi phí phục vụ")
    unallocated_cost = fields.Monetary("Chi phí chưa phân bổ")
    contribution = fields.Monetary("Đóng góp ròng ước tính")
    recovery_cost = fields.Monetary("Bù đắp đã thực hiện")
    ticket_count = fields.Integer("Ticket tiếp nhận")
    closed_count = fields.Integer("Ticket đang đóng")
    sla_known_count = fields.Integer("Ticket có SLA được theo dõi")
    sla_unknown_count = fields.Integer("Ticket chưa đo SLA")
    response_observed_count = fields.Integer("Đã ghi nhận phản hồi đầu tiên")
    response_on_time_count = fields.Integer("Phản hồi đã ghi nhận đúng hạn")
    response_overdue_count = fields.Integer("Chưa phản hồi và đã quá hạn")
    resolution_observed_count = fields.Integer("Đã ghi nhận giải quyết")
    resolution_on_time_count = fields.Integer("Giải quyết đã ghi nhận đúng hạn")
    resolution_overdue_count = fields.Integer("Chưa giải quyết và đã quá hạn")
    response_hours_sum = fields.Float("Tổng giờ phản hồi đã quan sát")
    resolution_hours_sum = fields.Float("Tổng giờ giải quyết đã quan sát")
    satisfaction_count = fields.Integer("Phản hồi hài lòng đã ghi nhận")
    satisfaction_sum = fields.Integer("Tổng điểm hài lòng")
    satisfied_count = fields.Integer("Phản hồi từ 4/5 điểm")
    recommendation_count = fields.Integer("Hồ sơ chăm sóc quan sát")
    due_count = fields.Integer("Đến hoặc quá kỳ mua lại")
    blocked_count = fields.Integer("Đang bị chặn chăm sóc")
    insufficient_count = fields.Integer("Chưa đủ lịch sử")
    contacted_count = fields.Integer("Đã liên hệ trong kỳ")
    converted_count = fields.Integer("Đơn mua lại đã liên kết")
    win_rate = fields.Float("Tỷ lệ Đạt/lead", compute="_compute_ratios", store=True, aggregator=False)
    response_on_time_rate = fields.Float("Tỷ lệ phản hồi đúng hạn/đã đo", compute="_compute_ratios", store=True, aggregator=False)
    resolution_on_time_rate = fields.Float("Tỷ lệ giải quyết đúng hạn/đã đo", compute="_compute_ratios", store=True, aggregator=False)
    satisfaction_average = fields.Float("Điểm hài lòng bình quân", compute="_compute_ratios", store=True, aggregator=False)
    average_response_hours = fields.Float("Giờ phản hồi bình quân", compute="_compute_ratios", store=True, aggregator=False)
    average_resolution_hours = fields.Float("Giờ giải quyết bình quân", compute="_compute_ratios", store=True, aggregator=False)
    conversion_rate = fields.Float("Tỷ lệ mua lại/đã liên hệ", compute="_compute_ratios", store=True, aggregator=False)
    cost_per_returned_customer = fields.Monetary("Chi phí gắn đơn/khách quay lại", compute="_compute_ratios", store=True, aggregator=False)
    lead_ids = fields.Many2many("crm.lead", string="Lead cấu thành")
    order_ids = fields.Many2many("sale.order", string="Đơn cấu thành", check_company=True)
    cost_ids = fields.Many2many("vinamilk.service.cost", string="Chi phí cấu thành", check_company=True)
    ticket_ids = fields.Many2many("helpdesk.ticket", string="Ticket cấu thành", check_company=True)
    case_ids = fields.Many2many("vinamilk.recovery.case", string="Hồ sơ phục hồi", check_company=True)
    compensation_ids = fields.Many2many("vinamilk.recovery.compensation", string="Bù đắp cấu thành", check_company=True)
    care_ids = fields.Many2many("vinamilk.care.recommendation", string="Chăm sóc cấu thành", check_company=True)

    @api.depends("lead_count", "won_count", "response_observed_count", "response_on_time_count",
                 "resolution_observed_count", "resolution_on_time_count", "satisfaction_count",
                 "satisfaction_sum", "response_hours_sum", "resolution_hours_sum", "contacted_count",
                 "converted_count", "service_cost", "order_ids.partner_id")
    def _compute_ratios(self):
        for row in self:
            row.win_rate = row.won_count / row.lead_count if row.lead_count else 0
            row.response_on_time_rate = row.response_on_time_count / row.response_observed_count if row.response_observed_count else 0
            row.resolution_on_time_rate = row.resolution_on_time_count / row.resolution_observed_count if row.resolution_observed_count else 0
            row.satisfaction_average = row.satisfaction_sum / row.satisfaction_count if row.satisfaction_count else 0
            row.average_response_hours = row.response_hours_sum / row.response_observed_count if row.response_observed_count else 0
            row.average_resolution_hours = row.resolution_hours_sum / row.resolution_observed_count if row.resolution_observed_count else 0
            row.conversion_rate = row.converted_count / row.contacted_count if row.contacted_count else 0
            customers = len(row.order_ids.partner_id) if row.kind == "repurchase" else 0
            row.cost_per_returned_customer = row.service_cost / customers if customers else 0

    def _open_source(self, model, ids, label):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": label, "res_model": model,
                "view_mode": "list,form", "domain": [("id", "in", ids)]}

    def action_leads(self):
        return self._open_source("crm.lead", self.lead_ids.ids, "Lead/cơ hội cấu thành")

    def action_orders(self):
        return self._open_source("sale.order", self.order_ids.ids, "Đơn cấu thành")

    def action_costs(self):
        return self._open_source("vinamilk.service.cost", self.cost_ids.ids, "Chi phí cấu thành")

    def action_tickets(self):
        return self._open_source("helpdesk.ticket", self.ticket_ids.ids, "Ticket cấu thành")

    def action_cases(self):
        return self._open_source("vinamilk.recovery.case", self.case_ids.ids, "Hồ sơ phục hồi cấu thành")

    def action_compensations(self):
        return self._open_source("vinamilk.recovery.compensation", self.compensation_ids.ids, "Bù đắp cấu thành")

    def action_cares(self):
        return self._open_source("vinamilk.care.recommendation", self.care_ids.ids, "Chăm sóc cấu thành")
