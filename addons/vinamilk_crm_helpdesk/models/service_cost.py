import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


def validate_nonnegative_values(values, field_names):
    for field_name in field_names:
        if field_name not in values:
            continue
        try:
            amount = float(values[field_name] or 0)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValidationError("Thời gian, đơn giá và chi phí phải là số hữu hạn không âm.") from exc
        if not math.isfinite(amount) or amount < 0:
            raise ValidationError("Thời gian, đơn giá và chi phí phải là số hữu hạn không âm.")


class VinamilkCostRate(models.Model):
    _name = "vinamilk.cost.rate"
    _description = "Đơn giá nguồn lực phục vụ khách hàng"
    _check_company_auto = True

    name = fields.Char("Chính sách đơn giá", required=True)
    company_id = fields.Many2one(
        "res.company", string="Công ty", required=True, default=lambda self: self.env.company, index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    active = fields.Boolean(default=True)
    monthly_cost_pool = fields.Monetary(
        "Chi phí nguồn lực/tháng", required=True,
        groups="vinamilk_crm_helpdesk.group_value_manager",
    )
    practical_capacity_minutes = fields.Float(
        "Công suất thực tế (phút/tháng)", required=True,
        groups="vinamilk_crm_helpdesk.group_value_manager",
    )
    cost_per_minute = fields.Float(
        "Đơn giá/phút", compute="_compute_cost_per_minute", store=True, digits=(16, 6),
        compute_sudo=True,
    )

    @api.model
    def _validate_rate_values(self, values):
        validate_nonnegative_values(values, ("monthly_cost_pool", "practical_capacity_minutes"))
        if "practical_capacity_minutes" in values and not float(values["practical_capacity_minutes"] or 0):
            raise ValidationError("Công suất thực tế phải lớn hơn 0 phút.")

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(["monthly_cost_pool", "practical_capacity_minutes"])
        prepared = [dict(defaults, **values) for values in vals_list]
        for values in prepared:
            self._validate_rate_values(values)
        return super().create(prepared)

    def write(self, values):
        self._validate_rate_values(values)
        return super().write(values)

    @api.depends("monthly_cost_pool", "practical_capacity_minutes")
    def _compute_cost_per_minute(self):
        for rate in self:
            amount = (
                rate.monthly_cost_pool / rate.practical_capacity_minutes
                if rate.practical_capacity_minutes > 0 else 0
            )
            if not math.isfinite(amount):
                raise ValidationError("Đơn giá/phút vượt phạm vi số hữu hạn.")
            rate.cost_per_minute = amount

    @api.constrains("monthly_cost_pool", "practical_capacity_minutes")
    def _check_rate_inputs(self):
        for rate in self:
            if not math.isfinite(rate.monthly_cost_pool) or rate.monthly_cost_pool < 0:
                raise ValidationError("Chi phí nguồn lực phải hữu hạn và không âm.")
            if not math.isfinite(rate.practical_capacity_minutes) or rate.practical_capacity_minutes <= 0:
                raise ValidationError("Công suất thực tế phải hữu hạn và lớn hơn 0 phút.")


class VinamilkServiceCost(models.Model):
    _name = "vinamilk.service.cost"
    _description = "Hoạt động và chi phí phục vụ khách hàng"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"
    _check_company_auto = True

    _source_fields = (
        "source_code", "source_message_id", "source_note", "source_workbook_sha256",
    )
    _numeric_fields = (
        "duration_minutes", "rate_per_minute", "direct_cost", "recovery_cost", "recorded_total",
    )

    name = fields.Char("Hoạt động", required=True, tracking=True)
    note = fields.Text("Nội dung và căn cứ chi phí", tracking=True)
    company_id = fields.Many2one(
        "res.company", string="Công ty", required=True, default=lambda self: self.env.company, index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    date = fields.Date("Ngày thực hiện", required=True, default=fields.Date.context_today, index=True)
    partner_id = fields.Many2one(
        "res.partner", string="Khách hàng", required=True, check_company=True, index=True,
    )
    order_id = fields.Many2one(
        "sale.order", string="Đơn hàng", check_company=True, ondelete="restrict",
    )
    ticket_id = fields.Many2one(
        "helpdesk.ticket", string="Khiếu nại", check_company=True, ondelete="restrict",
    )
    activity_type_id = fields.Many2one(
        "mail.activity.type", string="Loại hoạt động", required=True, ondelete="restrict",
    )
    user_id = fields.Many2one(
        "res.users", string="Người thực hiện", required=True,
        default=lambda self: self.env.user, check_company=True, index=True, tracking=True,
    )
    duration_minutes = fields.Float("Thời gian thực tế (phút)", default=0, tracking=True)
    costing_basis = fields.Selection(
        [("legacy_total", "Tổng chi phí đã ghi nhận từ nguồn"),
         ("time_abc", "ABC theo thời gian và chi phí trực tiếp")],
        string="Cơ sở tính chi phí", required=True, default="time_abc", tracking=True,
    )
    rate_id = fields.Many2one(
        "vinamilk.cost.rate", string="Chính sách đơn giá", check_company=True,
        ondelete="restrict", tracking=True,
    )
    rate_per_minute = fields.Float(
        "Đơn giá/phút tại lúc ghi nhận", readonly=True, digits=(16, 6), copy=False,
    )
    labor_cost = fields.Monetary("Chi phí thời gian ABC", compute="_compute_costs", store=True)
    direct_cost = fields.Monetary("Chi phí trực tiếp", default=0, tracking=True)
    recovery_cost = fields.Monetary("Chi phí bù đắp", default=0, tracking=True)
    recorded_total = fields.Monetary("Tổng chi phí nguồn", default=0, tracking=True)
    total_cost = fields.Monetary("Tổng chi phí phục vụ", compute="_compute_costs", store=True)
    state = fields.Selection(
        [("draft", "Nháp"), ("done", "Hoàn thành"), ("cancel", "Đã hủy")],
        string="Trạng thái", required=True, default="draft", readonly=True, copy=False, index=True, tracking=True,
    )
    source_code = fields.Char("Mã hoạt động gốc", readonly=True, copy=False, index=True)
    source_message_id = fields.Many2one(
        "mail.message", string="Ghi chú nguồn", readonly=True, copy=False, ondelete="restrict",
    )
    source_note = fields.Text("Nội dung gốc", readonly=True, copy=False)
    source_workbook_sha256 = fields.Char("SHA-256 workbook nguồn", readonly=True, copy=False)

    _sql_constraints = [
        ("source_code_company_unique", "unique(company_id, source_code)",
         "Mã hoạt động nguồn đã được nhập cho công ty này."),
    ]

    @api.depends(
        "costing_basis", "duration_minutes", "rate_per_minute", "direct_cost",
        "recovery_cost", "recorded_total", "currency_id",
    )
    def _compute_costs(self):
        for cost in self:
            labor = cost.duration_minutes * cost.rate_per_minute if cost.costing_basis == "time_abc" else 0
            if not math.isfinite(labor):
                raise ValidationError("Chi phí thời gian ABC phải là số hữu hạn.")
            cost.labor_cost = cost.currency_id.round(labor) if cost.currency_id else labor
            total = (
                cost.recorded_total if cost.costing_basis == "legacy_total"
                else cost.labor_cost + cost.direct_cost + cost.recovery_cost
            )
            if not math.isfinite(total):
                raise ValidationError("Tổng chi phí phải là số hữu hạn.")
            cost.total_cost = cost.currency_id.round(total) if cost.currency_id else total

    @api.constrains(
        "duration_minutes", "rate_per_minute", "direct_cost", "recovery_cost", "recorded_total",
    )
    def _check_nonnegative_costs(self):
        for cost in self:
            for field_name in (
                "duration_minutes", "rate_per_minute", "direct_cost", "recovery_cost", "recorded_total",
            ):
                value = cost[field_name]
                if not math.isfinite(value) or value < 0:
                    raise ValidationError("Thời gian, đơn giá và chi phí phải hữu hạn và không âm.")

    @api.constrains("costing_basis", "direct_cost", "recovery_cost", "recorded_total", "rate_id")
    def _check_costing_basis(self):
        for cost in self:
            if cost.costing_basis == "legacy_total" and (cost.direct_cost or cost.recovery_cost or cost.rate_id):
                raise ValidationError("Tổng chi phí nguồn đã bao gồm các khoản ghi nhận. Không nhập thêm thành phần vào cùng hoạt động.")
            if cost.costing_basis == "time_abc" and cost.recorded_total:
                raise ValidationError("Chi phí ABC được tính từ thời gian và thành phần trực tiếp. Tổng nguồn phải bằng 0.")

    @api.constrains("partner_id", "order_id", "ticket_id", "company_id", "rate_id")
    def _check_document_links(self):
        for cost in self:
            for document in (cost.partner_id, cost.order_id, cost.ticket_id, cost.rate_id):
                if document:
                    document.check_access("read")
            if cost.order_id and cost.order_id.partner_id != cost.partner_id:
                raise ValidationError("Đơn hàng phải thuộc khách hàng của hoạt động phục vụ.")
            if cost.ticket_id and cost.ticket_id.partner_id != cost.partner_id:
                raise ValidationError("Khiếu nại phải thuộc khách hàng của hoạt động phục vụ.")
            if cost.order_id and cost.ticket_id and cost.order_id not in cost.ticket_id.sale_order_ids:
                raise ValidationError("Đơn hàng phải được liên kết trên khiếu nại đã chọn.")

    def _is_value_manager(self):
        return self.env.su or self.env.user.has_group("vinamilk_crm_helpdesk.group_value_manager")

    def _check_operator(self):
        self.check_access("write")
        if not self._is_value_manager() and any(cost.user_id != self.env.user for cost in self):
            raise AccessError("Chỉ người thực hiện hoặc quản lý được xử lý hoạt động chi phí.")

    @api.onchange("rate_id", "costing_basis", "duration_minutes")
    def _onchange_rate_snapshot(self):
        for cost in self.filtered(lambda item: item.state == "draft"):
            if cost.costing_basis == "legacy_total":
                cost.rate_id = False
            cost.rate_per_minute = cost.rate_id.cost_per_minute if cost.costing_basis == "time_abc" else 0

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get([
            "company_id", "user_id", "costing_basis", "state", "rate_id",
            *self._source_fields, *self._numeric_fields,
        ])
        prepared = []
        manager = self._is_value_manager()
        for supplied in vals_list:
            values = dict(defaults, **supplied)
            validate_nonnegative_values(values, self._numeric_fields)
            if not manager and any(values.get(field_name) for field_name in self._source_fields):
                raise AccessError("Chỉ quản lý được nhập dữ liệu chi phí có nguồn gốc lịch sử.")
            if not manager and values.get("user_id") != self.env.uid:
                raise AccessError("Nhân viên chỉ được lập hoạt động chi phí cho chính mình.")
            if values.get("state") != "draft" and not (
                manager and values.get("source_code") and values.get("costing_basis") == "legacy_total"
                and values.get("state") == "done"
            ):
                raise UserError("Hoạt động mới phải ở trạng thái Nháp trước khi hoàn thành.")
            rate = self.env["vinamilk.cost.rate"].browse(values.get("rate_id"))
            if rate:
                rate.check_access("read")
            values["rate_per_minute"] = rate.cost_per_minute if values.get("costing_basis") == "time_abc" else 0
            prepared.append(values)
        return super().create(prepared)

    def write(self, vals):
        self._check_operator()
        if any(cost.source_code for cost in self):
            raise UserError("Hoạt động nguồn đã được đối soát và được giữ nguyên để truy vết.")
        if any(cost.state != "draft" for cost in self):
            raise UserError("Chỉ được sửa hoạt động Nháp. Quản lý có thể đưa hoạt động thủ công về Nháp.")
        if "state" in vals or "rate_per_minute" in vals:
            raise UserError("Dùng nút chuyển trạng thái. Đơn giá chốt được lấy từ chính sách chi phí.")
        if any(field_name in vals for field_name in self._source_fields):
            raise UserError("Thông tin nguồn chỉ được thiết lập khi nhập hoạt động lịch sử.")
        if not self._is_value_manager() and vals.get("user_id", self.env.uid) != self.env.uid:
            raise AccessError("Nhân viên chỉ được ghi nhận chi phí do chính mình thực hiện.")
        validate_nonnegative_values(vals, self._numeric_fields)
        if "rate_id" in vals or "costing_basis" in vals:
            for cost in self:
                rate = self.env["vinamilk.cost.rate"].browse(vals.get("rate_id", cost.rate_id.id))
                if rate:
                    rate.check_access("read")
                basis = vals.get("costing_basis", cost.costing_basis)
                values = dict(vals, rate_per_minute=rate.cost_per_minute if basis == "time_abc" else 0)
                super(VinamilkServiceCost, cost).write(values)
            return True
        return super().write(vals)

    def action_done(self):
        self._check_operator()
        for cost in self:
            if cost.source_code or cost.state != "draft":
                raise UserError("Chỉ hoạt động thủ công ở trạng thái Nháp mới có thể hoàn thành.")
            if cost.costing_basis == "legacy_total" and not self._is_value_manager():
                raise AccessError("Tổng chi phí ghi nhận sẵn cần được quản lý xác nhận.")
            if cost.costing_basis == "time_abc" and not cost.rate_id:
                raise ValidationError("Chọn chính sách đơn giá để ghi nhận chi phí ABC.")
            if cost.rate_id:
                cost.rate_id.check_access("read")
            snapshot = cost.rate_id.cost_per_minute if cost.costing_basis == "time_abc" else 0
            super(VinamilkServiceCost, cost).write({"rate_per_minute": snapshot, "state": "done"})
        return True

    def action_cancel(self):
        self._check_operator()
        if any(cost.source_code or cost.state != "draft" for cost in self):
            raise UserError("Chỉ hoạt động thủ công ở trạng thái Nháp mới có thể hủy.")
        return super().write({"state": "cancel"})

    def action_reset_draft(self):
        self._check_operator()
        if not self._is_value_manager():
            raise AccessError("Chỉ quản lý được mở lại hoạt động chi phí.")
        if any(cost.source_code for cost in self):
            raise UserError("Hoạt động nhập từ nguồn lịch sử được giữ nguyên để đối soát.")
        return super().write({"state": "draft"})

    def unlink(self):
        if any(cost.source_code or cost.state == "done" for cost in self):
            raise UserError("Không được xóa hoạt động đã hoàn thành hoặc có nguồn gốc lịch sử.")
        return super().unlink()
