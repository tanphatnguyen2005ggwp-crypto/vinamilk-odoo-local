from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HelpdeskTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    vinamilk_sale_team_ids = fields.Many2many("crm.team", string="Nhóm Sales phục vụ khiếu nại")


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    vinamilk_source_code = fields.Char("Mã khiếu nại gốc", readonly=True, copy=False, index=True)
    vinamilk_received_at = fields.Datetime(
        "Ngày tiếp nhận", default=fields.Datetime.now, tracking=True, copy=False,
    )
    vinamilk_deadline = fields.Date("Hạn xử lý", tracking=True, copy=False, index=True)
    vinamilk_result = fields.Text("Kết quả xử lý", tracking=True, copy=False)
    vinamilk_overdue = fields.Boolean("Quá hạn", compute="_compute_vinamilk_overdue", search="_search_vinamilk_overdue")

    _sql_constraints = [
        ("vinamilk_source_unique", "unique(company_id, vinamilk_source_code)",
         "Mã khiếu nại gốc đã tồn tại trong công ty."),
    ]

    def _vinamilk_today(self):
        return fields.Date.context_today(self.with_context(tz="Asia/Ho_Chi_Minh"))

    @api.depends("vinamilk_deadline", "stage_id.closed")
    def _compute_vinamilk_overdue(self):
        today = self._vinamilk_today()
        for ticket in self:
            ticket.vinamilk_overdue = bool(
                ticket.vinamilk_deadline and ticket.vinamilk_deadline < today and not ticket.closed
            )

    @api.model
    def _search_vinamilk_overdue(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise ValueError("Quá hạn chỉ hỗ trợ so sánh với giá trị đúng/sai.")
        today = self._vinamilk_today()
        if (operator == "=") == value:
            return [("vinamilk_deadline", "<", today), ("closed", "=", False)]
        return ["|", "|", ("closed", "=", True), ("vinamilk_deadline", "=", False),
                ("vinamilk_deadline", ">=", today)]

    @api.onchange("partner_id", "company_id")
    def _onchange_vinamilk_orders(self):
        self.sale_order_ids = self.sale_order_ids.filtered(
            lambda order: order.partner_id == self.partner_id and order.company_id == self.company_id
        )

    @api.constrains("partner_id", "company_id", "team_id", "sale_order_ids")
    def _check_vinamilk_order_links(self):
        for ticket in self:
            if ticket.partner_id.company_id and ticket.partner_id.company_id != ticket.company_id:
                raise ValidationError("Khách hàng phải thuộc cùng công ty với khiếu nại.")
            if ticket.team_id.company_id and ticket.team_id.company_id != ticket.company_id:
                raise ValidationError("Nhóm Helpdesk phải thuộc cùng công ty với khiếu nại.")
            ticket.sale_order_ids.check_access("read")
            for order in ticket.sale_order_ids:
                if ticket.partner_id != order.partner_id or ticket.company_id != order.company_id:
                    raise ValidationError("Đơn hàng phải cùng khách hàng và công ty với khiếu nại.")
                scope = ticket.team_id.vinamilk_sale_team_ids
                if scope and order.team_id not in scope:
                    raise ValidationError("Đơn hàng nằm ngoài phạm vi Sales của nhóm Helpdesk.")

    @api.constrains("vinamilk_received_at", "vinamilk_deadline")
    def _check_vinamilk_deadline(self):
        for ticket in self.filtered(lambda record: record.vinamilk_received_at and record.vinamilk_deadline):
            received = fields.Datetime.context_timestamp(
                ticket.with_context(tz="Asia/Ho_Chi_Minh"), ticket.vinamilk_received_at,
            ).date()
            if ticket.vinamilk_deadline < received:
                raise ValidationError("Hạn xử lý không được trước ngày tiếp nhận.")
