"""Customer service recovery. Historical business records remain untouched."""
import math
from datetime import timedelta

import pytz
from psycopg2 import errors

from odoo import api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


QUIET = dict(tracking_disable=True, mail_create_nolog=True, mail_create_nosubscribe=True,
             mail_auto_subscribe_no_notify=True, mail_notify_force_send=False,
             mail_activity_quick_update=True)


def is_manager(env):
    return env.su or env.user.has_group("vinamilk_crm_helpdesk.group_value_manager")


class SlaPolicy(models.Model):
    _name = "vinamilk.sla.policy"
    _description = "Cam kết phục hồi dịch vụ"
    _order = "sequence,id"
    _check_company_auto = True

    name = fields.Char("Chính sách", required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", string="Công ty", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    category_id = fields.Many2one("helpdesk.ticket.category", string="Loại khiếu nại", check_company=True)
    priority = fields.Selection([("0", "Thấp"), ("1", "Trung bình"), ("2", "Cao"),
                                 ("3", "Rất cao")], string="Mức độ (để trống: mọi mức)")
    calendar_id = fields.Many2one("resource.calendar", string="Lịch làm việc", required=True,
                                  check_company=True)
    response_hours = fields.Float("Giờ làm việc đến phản hồi đầu tiên", required=True, default=4)
    resolution_hours = fields.Float("Giờ làm việc đến giải quyết", required=True, default=16)
    reminder_hours = fields.Float("Nhắc trước hạn (giờ thực)", required=True, default=1)
    approval_limit = fields.Monetary("Ngưỡng quản lý phê duyệt", required=True, default=100000)
    escalation_user_id = fields.Many2one("res.users", string="Quản lý nhận chuyển cấp",
                                        required=True, check_company=True)
    quality_threshold = fields.Integer("Số phản ánh để cảnh báo cùng lô", default=2, required=True)
    quality_window_days = fields.Integer("Cửa sổ cảnh báo chất lượng (ngày)", default=30, required=True)
    notes = fields.Text("Cơ sở chính sách", default="Chính sách minh họa, cần doanh nghiệp xác nhận trước vận hành.")

    @api.constrains("response_hours", "resolution_hours", "reminder_hours", "approval_limit",
                    "quality_threshold", "quality_window_days")
    def _check_inputs(self):
        for policy in self:
            amounts = (policy.response_hours, policy.resolution_hours, policy.reminder_hours,
                       policy.approval_limit)
            if any(not math.isfinite(v) or v < 0 for v in amounts):
                raise ValidationError("Thời gian và ngưỡng chi phí phải hữu hạn, không âm.")
            if not policy.response_hours or policy.resolution_hours < policy.response_hours:
                raise ValidationError("Giờ phản hồi phải dương và không vượt giờ giải quyết.")
            if policy.quality_threshold < 2 or policy.quality_window_days < 1:
                raise ValidationError("Cảnh báo cần ít nhất hai phản ánh và cửa sổ ngày dương.")

    @api.constrains("calendar_id", "escalation_user_id", "company_id")
    def _check_policy_scope(self):
        for policy in self:
            if policy.company_id not in policy.escalation_user_id.company_ids:
                raise ValidationError("Quản lý chuyển cấp phải được phép vào công ty chính sách.")
            if not policy.escalation_user_id.has_group("vinamilk_crm_helpdesk.group_value_manager"):
                raise ValidationError("Người nhận chuyển cấp cần quyền quản lý giá trị khách hàng.")

    @api.model
    def _for_ticket(self, ticket):
        policies = self.search([("company_id", "=", ticket.company_id.id)])
        return policies.filtered(lambda p: (not p.category_id or p.category_id == ticket.category_id)
                                 and (not p.priority or p.priority == ticket.priority))[:1]


class RecoveryCase(models.Model):
    _name = "vinamilk.recovery.case"
    _description = "Hồ sơ phục hồi trải nghiệm"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "ticket_id"
    _order = "received_at desc,id desc"
    _check_company_auto = True

    ticket_id = fields.Many2one("helpdesk.ticket", string="Khiếu nại", required=True,
                                ondelete="restrict", check_company=True, index=True)
    company_id = fields.Many2one(related="ticket_id.company_id", store=True, index=True)
    partner_id = fields.Many2one(related="ticket_id.partner_id", string="Khách hàng", store=True, index=True)
    user_id = fields.Many2one(related="ticket_id.user_id", string="Người xử lý", store=True, index=True)
    team_id = fields.Many2one(related="ticket_id.team_id", string="Nhóm dịch vụ", store=True, index=True)
    category_id = fields.Many2one(related="ticket_id.category_id", string="Loại khiếu nại", store=True)
    channel_id = fields.Many2one(related="ticket_id.channel_id", string="Kênh tiếp nhận", store=True)
    closed = fields.Boolean(related="ticket_id.closed", string="Ticket đã đóng")
    policy_id = fields.Many2one("vinamilk.sla.policy", string="Chính sách SLA", required=True,
                                check_company=True, ondelete="restrict")
    received_at = fields.Datetime("Tiếp nhận lúc", required=True, readonly=True)
    first_response_at = fields.Datetime("Phản hồi đầu tiên lúc", readonly=True, copy=False)
    resolved_at = fields.Datetime("Giải quyết lúc", readonly=True, copy=False)
    response_due = fields.Datetime("Hạn phản hồi", readonly=True)
    resolution_due = fields.Datetime("Hạn giải quyết", readonly=True)
    monitoring_enabled = fields.Boolean("Theo dõi SLA và nhắc việc", default=True, readonly=True)
    reminder_hours = fields.Float("Nhắc trước hạn đã chốt", readonly=True)
    approval_limit = fields.Monetary("Ngưỡng duyệt đã chốt", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    escalation_user_id = fields.Many2one("res.users", string="Quản lý chuyển cấp đã chốt", readonly=True)
    response_late = fields.Boolean("Phản hồi trễ", compute="_compute_service_status")
    resolution_late = fields.Boolean("Giải quyết trễ", compute="_compute_service_status")
    satisfaction_score = fields.Integer("Điểm hài lòng (1–5, 0: chưa có)")
    feedback = fields.Text("Phản hồi khách hàng")
    feedback_at = fields.Datetime("Ghi nhận phản hồi lúc", readonly=True)
    feedback_user_id = fields.Many2one("res.users", string="Người ghi nhận", readonly=True)
    response_note = fields.Text("Nội dung phản hồi đầu tiên")
    resolution_note = fields.Text("Căn cứ giải quyết")
    product_id = fields.Many2one("product.product", string="Sản phẩm phản ánh", check_company=True)
    lot_code = fields.Char("Mã lô khách cung cấp")
    expiry_date = fields.Date("Hạn sử dụng khách cung cấp")
    is_quality_case = fields.Boolean("Phản ánh chất lượng", default=False)
    event_ids = fields.One2many("vinamilk.recovery.event", "case_id", string="Nhật ký xử lý")
    compensation_ids = fields.One2many("vinamilk.recovery.compensation", "case_id", string="Đề xuất bù đắp")
    quality_alert_ids = fields.Many2many("vinamilk.quality.alert", compute="_compute_alerts",
                                        string="Cảnh báo chất lượng")

    _sql_constraints = [("ticket_unique", "unique(ticket_id)", "Ticket đã có hồ sơ phục hồi.")]
    _protected = {"ticket_id", "policy_id", "received_at", "first_response_at", "resolved_at",
                  "response_due", "resolution_due", "monitoring_enabled", "reminder_hours",
                  "approval_limit", "escalation_user_id", "feedback_at", "feedback_user_id"}

    @api.depends("first_response_at", "resolved_at", "response_due", "resolution_due", "monitoring_enabled")
    def _compute_service_status(self):
        now = fields.Datetime.now()
        for case in self:
            case.response_late = bool(case.monitoring_enabled and case.response_due
                                       and (case.first_response_at or now) > case.response_due)
            case.resolution_late = bool(case.monitoring_enabled and case.resolution_due
                                         and (case.resolved_at or now) > case.resolution_due)

    def _compute_alerts(self):
        for case in self:
            case.quality_alert_ids = self.env["vinamilk.quality.alert"].search([("case_ids", "in", case.id)])

    def _check_operator(self):
        self.check_access("write")
        self.ticket_id.check_access("write")
        if self.company_id - self.env.companies:
            raise AccessError("Hồ sơ không thuộc công ty được phép.")

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for supplied in vals_list:
            values = dict(supplied)
            forbidden = (self._protected - {"ticket_id", "policy_id"}) & values.keys()
            if forbidden:
                raise UserError("Thời điểm và mốc SLA do hệ thống ghi nhận khi tạo hồ sơ.")
            ticket = self.env["helpdesk.ticket"].browse(values.get("ticket_id")).exists()
            ticket.ensure_one()
            ticket.check_access("read")
            policy = self.env["vinamilk.sla.policy"].browse(values.get("policy_id")).exists()
            policy.ensure_one()
            policy.check_access("read")
            if policy.company_id != ticket.company_id:
                raise ValidationError("Chính sách và ticket phải cùng công ty.")
            historical = bool(ticket.vinamilk_source_code)
            received = ticket.vinamilk_received_at or fields.Datetime.now()
            values.update({"received_at": received, "monitoring_enabled": not historical,
                           "reminder_hours": policy.reminder_hours, "approval_limit": policy.approval_limit,
                           "escalation_user_id": policy.escalation_user_id.id})
            if not historical:
                start = pytz.utc.localize(fields.Datetime.to_datetime(received))
                for field, hours in (("response_due", policy.response_hours),
                                     ("resolution_due", policy.resolution_hours)):
                    planned = policy.calendar_id.plan_hours(hours, start, compute_leaves=True)
                    if not planned:
                        raise ValidationError("Lịch làm việc không có công suất để tính hạn SLA.")
                    values[field] = planned.astimezone(pytz.utc).replace(tzinfo=None)
            if ticket.category_id == self.env.ref("vinamilk_crm_helpdesk.category_quality", raise_if_not_found=False):
                values["is_quality_case"] = True
            prepared.append(values)
        cases = super().create(prepared)
        cases._update_quality_alerts()
        return cases

    def write(self, values):
        self._check_operator()
        if self._protected & values.keys():
            raise UserError("Dùng nút nghiệp vụ để ghi nhận mốc thời gian và giữ nguyên SLA đã chốt.")
        if {"satisfaction_score", "feedback"} & values.keys() and any(case.feedback_at for case in self):
            raise UserError("Phản hồi đã ghi nhận được giữ nguyên để truy vết.")
        result = super().write(values)
        if {"product_id", "lot_code", "expiry_date", "is_quality_case"} & values.keys():
            self._update_quality_alerts()
        return result

    @api.constrains("satisfaction_score", "lot_code")
    def _check_feedback(self):
        if any(not 0 <= case.satisfaction_score <= 5 for case in self):
            raise ValidationError("Điểm hài lòng từ 1 đến 5; 0 nghĩa là chưa có phản hồi.")

    def action_first_response(self):
        self._check_operator()
        for case in self:
            if case.first_response_at or not case.monitoring_enabled:
                raise UserError("Hồ sơ lịch sử hoặc đã phản hồi không ghi lại mốc phản hồi mới.")
            if not case.response_note:
                raise ValidationError("Ghi nội dung phản hồi thực tế trước khi xác nhận.")
            super(RecoveryCase, case).write({"first_response_at": fields.Datetime.now()})
        return True

    def action_resolve(self):
        self._check_operator()
        for case in self:
            if not case.ticket_id.closed:
                raise UserError("Hoàn tất xử lý và đóng ticket trước khi xác nhận giải quyết.")
            if not case.monitoring_enabled or case.resolved_at:
                raise UserError("Hồ sơ lịch sử hoặc đã giải quyết được giữ nguyên mốc thời gian.")
            if not case.resolution_note:
                raise ValidationError("Ghi căn cứ giải quyết trước khi xác nhận.")
            super(RecoveryCase, case).write({"resolved_at": fields.Datetime.now()})
            case._ensure_event("survey", case.user_id or case.escalation_user_id)
        return True

    def action_record_feedback(self):
        self._check_operator()
        for case in self:
            if not case.ticket_id.closed or not case.satisfaction_score or not case.feedback:
                raise ValidationError("Ticket phải đóng; nhập điểm 1–5 và nội dung phản hồi thực tế.")
            if case.feedback_at:
                raise UserError("Phản hồi đã được ghi nhận.")
            super(RecoveryCase, case).write({"feedback_at": fields.Datetime.now(),
                                            "feedback_user_id": self.env.uid})
            events = case.event_ids.filtered(lambda e: e.kind == "survey")
            events.activity_id.with_context(**QUIET).action_feedback(feedback="Đã ghi nhận phản hồi có cấu trúc.")
        return True

    def action_compensation(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Đề xuất bù đắp",
                "res_model": "vinamilk.recovery.compensation", "view_mode": "list,form",
                "domain": [("case_id", "=", self.id)], "context": {"default_case_id": self.id}}

    def _ensure_event(self, kind, user):
        self.ensure_one()
        # Serialize transitions on each case; event remains after activity completion.
        self.env.cr.execute("SELECT id FROM vinamilk_recovery_case WHERE id=%s FOR UPDATE", (self.id,))
        events = self.env["vinamilk.recovery.event"].sudo()
        if events.search_count([("case_id", "=", self.id), ("kind", "=", kind)]):
            return False
        if not user or not user.active:
            return False
        names = {"response_reminder": "Sắp đến hạn phản hồi khách", "resolution_reminder": "Sắp đến hạn giải quyết",
                 "response_escalation": "Chuyển cấp: quá hạn phản hồi", "resolution_escalation": "Chuyển cấp: quá hạn giải quyết",
                 "survey": "Khảo sát hài lòng sau xử lý"}
        activity = self.env["mail.activity"].sudo().with_context(**QUIET).create({
            "res_model_id": self.env["ir.model"]._get_id(self._name), "res_id": self.id,
            "activity_type_id": self.env.ref("vinamilk_crm_helpdesk.activity_recovery_todo").id,
            "summary": names[kind], "note": "Mở hồ sơ phục hồi để đối chiếu ticket và thực hiện công việc.",
            "user_id": user.id, "date_deadline": fields.Date.context_today(self),
        })
        events.create({"case_id": self.id, "kind": kind, "activity_id": activity.id,
                       "assigned_user_id": user.id})
        return True

    @api.model
    def _cron_monitor(self):
        now = fields.Datetime.now()
        cases = self.sudo().search([("monitoring_enabled", "=", True)])
        count = 0
        for case in cases:
            if case.ticket_id.closed:
                if not case.feedback_at:
                    count += bool(case._ensure_event("survey", case.user_id or case.escalation_user_id))
                continue
            for field, completed, prefix in (("response_due", "first_response_at", "response"),
                                               ("resolution_due", "resolved_at", "resolution")):
                if case[completed] or not case[field]:
                    continue
                if now > case[field]:
                    count += bool(case._ensure_event(prefix + "_escalation", case.escalation_user_id))
                elif now >= case[field] - timedelta(hours=case.reminder_hours):
                    count += bool(case._ensure_event(prefix + "_reminder", case.user_id or case.escalation_user_id))
        cases._update_quality_alerts()
        return count

    def _update_quality_alerts(self):
        alerts = self.env["vinamilk.quality.alert"].sudo()
        for case in self.filtered(lambda c: c.is_quality_case and c.product_id and c.lot_code):
            code = case.lot_code.strip().upper()
            start = case.received_at - timedelta(days=case.policy_id.quality_window_days)
            end = case.received_at + timedelta(days=case.policy_id.quality_window_days)
            candidates = self.sudo().search([("company_id", "=", case.company_id.id),
                                             ("is_quality_case", "=", True), ("product_id", "=", case.product_id.id),
                                             ("received_at", ">=", start), ("received_at", "<=", end)])
            candidates = candidates.filtered(lambda c: (c.lot_code or "").strip().upper() == code)
            if len(candidates) < case.policy_id.quality_threshold:
                continue
            # Locks product to protect the company/product/lot search-create pair.
            self.env.cr.execute("SELECT id FROM product_product WHERE id=%s FOR UPDATE", (case.product_id.id,))
            alert = alerts.search([("company_id", "=", case.company_id.id),
                                    ("product_id", "=", case.product_id.id), ("lot_code", "=", code)], limit=1)
            if alert:
                alert.write({"case_ids": [Command.link(i) for i in candidates.ids]})
            else:
                alerts.create({"company_id": case.company_id.id, "product_id": case.product_id.id,
                               "lot_code": code, "case_ids": [Command.set(candidates.ids)]})

    def unlink(self):
        raise UserError("Hồ sơ phục hồi được giữ để đối soát; không xóa nhật ký xử lý.")


class RecoveryEvent(models.Model):
    _name = "vinamilk.recovery.event"
    _description = "Nhật ký nhắc việc và chuyển cấp"
    _order = "create_date desc,id desc"

    case_id = fields.Many2one("vinamilk.recovery.case", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="case_id.company_id", store=True, index=True)
    kind = fields.Selection([(k, n) for k, n in (
        ("response_reminder", "Nhắc phản hồi"), ("resolution_reminder", "Nhắc giải quyết"),
        ("response_escalation", "Chuyển cấp phản hồi"), ("resolution_escalation", "Chuyển cấp giải quyết"),
        ("survey", "Khảo sát sau xử lý"))], string="Sự kiện", required=True)
    activity_id = fields.Many2one("mail.activity", string="Hoạt động", ondelete="set null")
    assigned_user_id = fields.Many2one("res.users", string="Người nhận", required=True)
    _sql_constraints = [("case_kind_unique", "unique(case_id,kind)", "Sự kiện đã được ghi nhận cho hồ sơ.")]


class QualityAlert(models.Model):
    _name = "vinamilk.quality.alert"
    _description = "Cảnh báo phản ánh chất lượng cùng lô"
    _rec_name = "lot_code"
    _check_company_auto = True

    company_id = fields.Many2one("res.company", string="Công ty", required=True,
                                 default=lambda self: self.env.company)
    product_id = fields.Many2one("product.product", string="Sản phẩm", required=True, check_company=True)
    lot_code = fields.Char("Mã lô khách cung cấp", required=True)
    case_ids = fields.Many2many("vinamilk.recovery.case", string="Phản ánh liên quan", check_company=True)
    case_count = fields.Integer("Số hồ sơ liên quan", compute="_compute_case_count")
    review_note = fields.Text("Kết quả kiểm tra của quản lý")
    state = fields.Selection([("open", "Cần kiểm tra"), ("reviewed", "Đã kiểm tra")], default="open", required=True)
    _sql_constraints = [("company_product_lot_unique", "unique(company_id,product_id,lot_code)",
                         "Lô sản phẩm đã có cảnh báo trong công ty.")]

    @api.depends("case_ids")
    def _compute_case_count(self):
        for alert in self:
            alert.case_count = len(alert.case_ids)

    def action_cases(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Hồ sơ phản ánh cùng lô",
                "res_model": "vinamilk.recovery.case", "view_mode": "list,form",
                "domain": [("id", "in", self.case_ids.ids)]}


class RecoveryCompensation(models.Model):
    _name = "vinamilk.recovery.compensation"
    _description = "Đề xuất và phê duyệt bù đắp dịch vụ"
    _inherit = ["mail.thread"]
    _rec_name = "name"
    _check_company_auto = True

    name = fields.Char("Đề xuất", required=True)
    case_id = fields.Many2one("vinamilk.recovery.case", string="Hồ sơ phục hồi", required=True,
                              ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="case_id.company_id", store=True)
    partner_id = fields.Many2one(related="case_id.partner_id", store=True, string="Khách hàng")
    currency_id = fields.Many2one(related="company_id.currency_id")
    amount = fields.Monetary("Chi phí bù đắp đề xuất", required=True)
    type = fields.Selection([("supplement", "Giao bổ sung"), ("refund", "Bồi hoàn"), ("gift", "Quà chăm sóc")],
                            string="Hình thức", required=True, default="supplement")
    reason = fields.Text("Lý do và căn cứ", required=True)
    requester_id = fields.Many2one("res.users", string="Người đề nghị", required=True,
                                   default=lambda self: self.env.user, readonly=True)
    approver_id = fields.Many2one("res.users", string="Người phê duyệt", readonly=True, copy=False)
    submitted_at = fields.Datetime("Trình duyệt lúc", readonly=True)
    approved_at = fields.Datetime("Quyết định lúc", readonly=True)
    executed_at = fields.Datetime("Ghi nhận thực hiện lúc", readonly=True)
    above_limit = fields.Boolean("Vượt ngưỡng chính sách", compute="_compute_above_limit")
    state = fields.Selection([("draft", "Nháp"), ("submitted", "Chờ duyệt"), ("approved", "Đã duyệt"),
                              ("rejected", "Từ chối"), ("executed", "Đã ghi chi phí")],
                             default="draft", required=True, readonly=True, tracking=True)
    execution_note = fields.Text("Căn cứ thực hiện thực tế")
    rate_id = fields.Many2one("vinamilk.cost.rate", string="Chính sách chi phí", check_company=True,
                              help="Số phút bằng 0; toàn bộ tiền ghi vào chi phí bù đắp.")
    cost_id = fields.Many2one("vinamilk.service.cost", string="Chi phí đã ghi nhận", readonly=True,
                              copy=False, ondelete="restrict", check_company=True)

    @api.depends("amount", "case_id.approval_limit")
    def _compute_above_limit(self):
        for record in self:
            record.above_limit = record.amount > record.case_id.approval_limit

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if (values.get("state", "draft") != "draft" or values.get("approver_id") or values.get("cost_id")
                    or values.get("submitted_at") or values.get("approved_at") or values.get("executed_at")):
                raise UserError("Đề xuất mới phải ở trạng thái Nháp, chưa có quyết định và chi phí.")
            if values.get("requester_id", self.env.uid) != self.env.uid:
                raise AccessError("Người đề nghị phải là tài khoản đang thao tác.")
            amount = float(values.get("amount", 0))
            if not math.isfinite(amount) or amount <= 0:
                raise ValidationError("Chi phí bù đắp phải hữu hạn và lớn hơn 0.")
            case = self.env["vinamilk.recovery.case"].browse(values.get("case_id")).exists()
            case.ensure_one()
            case.check_access("read")
            case.ticket_id.check_access("read")
        return super().create(vals_list)

    def _check_actor(self):
        self.check_access("write")
        self.case_id.ticket_id.check_access("read")
        if not is_manager(self.env) and any(record.requester_id != self.env.user for record in self):
            raise AccessError("Chỉ người đề nghị hoặc quản lý được xử lý đề xuất.")

    def write(self, values):
        self._check_actor()
        if {"state", "approver_id", "requester_id", "cost_id", "submitted_at", "approved_at", "executed_at"} & values.keys():
            raise UserError("Dùng các nút nghiệp vụ để trình, duyệt và thực hiện đề xuất.")
        if {"case_id", "amount", "type", "reason"} & values.keys() and any(r.state != "draft" for r in self):
            raise UserError("Nội dung đề xuất đã trình duyệt được giữ nguyên.")
        if "amount" in values:
            amount = float(values["amount"])
            if not math.isfinite(amount) or amount <= 0:
                raise ValidationError("Chi phí bù đắp phải hữu hạn và lớn hơn 0.")
        if any(r.state == "executed" for r in self):
            raise UserError("Khoản đã ghi chi phí được giữ nguyên để đối soát.")
        return super().write(values)

    def action_submit(self):
        self._check_actor()
        for record in self:
            if record.state != "draft" or not record.partner_id:
                raise UserError("Chỉ trình đề xuất Nháp có khách hàng trên ticket.")
            super(RecoveryCompensation, record).write({"state": "submitted", "submitted_at": fields.Datetime.now()})
        return True

    def _decision(self, state):
        self._check_actor()
        if not is_manager(self.env):
            raise AccessError("Chỉ quản lý được quyết định đề xuất bù đắp.")
        for record in self:
            if record.state != "submitted" or record.requester_id == self.env.user:
                raise UserError("Đề xuất phải chờ duyệt và người duyệt phải khác người đề nghị.")
            super(RecoveryCompensation, record).write({"state": state, "approver_id": self.env.uid,
                                                       "approved_at": fields.Datetime.now()})
        return True

    def action_approve(self):
        return self._decision("approved")

    def action_reject(self):
        return self._decision("rejected")

    def action_execute(self):
        self._check_actor()
        for record in self:
            self.env.cr.execute("SELECT id FROM vinamilk_recovery_compensation WHERE id=%s FOR UPDATE", (record.id,))
            record.invalidate_recordset(["state", "cost_id"])
            if record.state != "approved" or record.cost_id:
                raise UserError("Chỉ ghi nhận một lần cho đề xuất đã được duyệt.")
            if not record.execution_note or not record.rate_id:
                raise ValidationError("Nhập căn cứ thực hiện và chọn chính sách chi phí trước khi ghi nhận.")
            if record.rate_id.company_id != record.company_id:
                raise ValidationError("Chính sách chi phí phải cùng công ty với đề xuất.")
            ticket = record.case_id.ticket_id
            cost = self.env["vinamilk.service.cost"].with_context(**QUIET).create({
                "name": "Bù đắp · " + record.name, "company_id": record.company_id.id,
                "partner_id": record.partner_id.id, "ticket_id": ticket.id,
                "activity_type_id": self.env.ref("vinamilk_crm_helpdesk.activity_recovery_cost").id,
                "user_id": self.env.uid, "costing_basis": "time_abc", "duration_minutes": 0,
                "rate_id": record.rate_id.id, "recovery_cost": record.amount,
                "note": record.execution_note,
            })
            cost.action_done()
            super(RecoveryCompensation, record).write({"state": "executed", "executed_at": fields.Datetime.now(),
                                                       "cost_id": cost.id})
        return True

    def unlink(self):
        if any(record.state != "draft" for record in self):
            raise UserError("Không xóa đề xuất đã trình duyệt.")
        return super().unlink()


class HelpdeskRecovery(models.Model):
    _inherit = "helpdesk.ticket"

    recovery_case_ids = fields.One2many("vinamilk.recovery.case", "ticket_id", string="Phục hồi trải nghiệm")

    def action_recovery_case(self):
        self.ensure_one()
        self.check_access("read")
        case = self.env["vinamilk.recovery.case"].search([("ticket_id", "=", self.id)], limit=1)
        if not case:
            policy = self.env["vinamilk.sla.policy"]._for_ticket(self)
            if not policy:
                raise UserError("Chưa có chính sách SLA phù hợp với công ty, loại và mức độ ticket.")
            case = self.env["vinamilk.recovery.case"].with_context(**QUIET).create({
                "ticket_id": self.id, "policy_id": policy.id})
        return {"type": "ir.actions.act_window", "name": "Phục hồi trải nghiệm",
                "res_model": "vinamilk.recovery.case", "view_mode": "form", "res_id": case.id}

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        for ticket in tickets.filtered(lambda t: not t.vinamilk_source_code):
            policy = self.env["vinamilk.sla.policy"]._for_ticket(ticket)
            if policy:
                self.env["vinamilk.recovery.case"].with_context(**QUIET).create({
                    "ticket_id": ticket.id, "policy_id": policy.id})
        return tickets
