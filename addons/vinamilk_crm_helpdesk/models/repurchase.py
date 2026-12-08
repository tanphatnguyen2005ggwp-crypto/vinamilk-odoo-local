import math
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from odoo import api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


MANAGER = "vinamilk_crm_helpdesk.group_value_manager"
VN = ZoneInfo("Asia/Ho_Chi_Minh")


def vietnam_day(value):
    return value.replace(tzinfo=ZoneInfo("UTC")).astimezone(VN).date()


class CarePreference(models.Model):
    _name = "vinamilk.care.preference"
    _description = "Lựa chọn và giới hạn chăm sóc khách hàng"
    _rec_name = "partner_id"
    _check_company_auto = True

    company_id = fields.Many2one("res.company", string="Công ty", required=True, default=lambda s: s.env.company)
    partner_id = fields.Many2one("res.partner", string="Khách hàng", required=True, check_company=True, ondelete="restrict")
    owner_id = fields.Many2one("res.users", string="Người phụ trách", required=True, default=lambda s: s.env.user, check_company=True)
    consent = fields.Selection([("unknown", "Chưa xác nhận"), ("allowed", "Đồng ý nhận chăm sóc"), ("declined", "Từ chối chăm sóc")], string="Lựa chọn nhận chăm sóc", required=True, default="unknown")
    consent_note = fields.Text("Căn cứ xác nhận lựa chọn")
    contact_interval_days = fields.Integer("Khoảng cách tối thiểu giữa hai lần liên hệ (ngày)", required=True, default=14)
    cycle_override_days = fields.Float("Chu kỳ điều chỉnh (ngày)", help="Để 0 để dùng trung vị lịch sử. Điều chỉnh áp dụng cho các nhóm sản phẩm của khách.")
    cycle_note = fields.Text("Căn cứ điều chỉnh chu kỳ")
    pending_recommendation_id = fields.Many2one("vinamilk.care.recommendation", string="Lịch chăm sóc đang chờ", readonly=True, ondelete="set null")
    last_contact_at = fields.Datetime("Lần liên hệ gần nhất đã xác nhận", readonly=True)

    _sql_constraints = [("company_partner_unique", "unique(company_id,partner_id)", "Mỗi khách có một lựa chọn chăm sóc trong công ty.")]

    @api.constrains("consent", "consent_note", "contact_interval_days", "cycle_override_days", "cycle_note")
    def _check_preferences(self):
        for pref in self:
            if pref.consent != "unknown" and not (pref.consent_note or "").strip():
                raise ValidationError("Ghi căn cứ khách đồng ý hoặc từ chối nhận chăm sóc.")
            if not 1 <= pref.contact_interval_days <= 365:
                raise ValidationError("Khoảng cách liên hệ phải từ 1 đến 365 ngày.")
            if not math.isfinite(pref.cycle_override_days) or not 0 <= pref.cycle_override_days <= 3650:
                raise ValidationError("Chu kỳ phải hữu hạn, từ 0 đến 3650 ngày.")
            if pref.cycle_override_days and not (pref.cycle_note or "").strip():
                raise ValidationError("Ghi căn cứ khi điều chỉnh chu kỳ mua.")

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get("pending_recommendation_id") or v.get("last_contact_at") for v in vals_list):
            raise UserError("Mốc liên hệ được ghi qua nghiệp vụ chăm sóc.")
        if not self.env.su and not self.env.user.has_group(MANAGER):
            for vals in vals_list:
                if vals.get("owner_id", self.env.uid) != self.env.uid:
                    raise AccessError("Nhân viên chỉ lập lựa chọn chăm sóc do mình phụ trách.")
        return super().create(vals_list)

    def write(self, vals):
        if {"pending_recommendation_id", "last_contact_at"}.intersection(vals):
            raise UserError("Mốc liên hệ được ghi qua nghiệp vụ chăm sóc.")
        self.check_access("write")
        if not self.env.su and not self.env.user.has_group(MANAGER):
            if any(p.owner_id != self.env.user for p in self) or vals.get("owner_id", self.env.uid) != self.env.uid:
                raise AccessError("Chỉ người phụ trách hoặc quản lý được sửa lựa chọn chăm sóc.")
        return super().write(vals)

    def _set_contact_slot(self, values):
        if not self.env.su or set(values) - {"pending_recommendation_id", "last_contact_at"}:
            raise AccessError("Chỉ bộ xử lý chăm sóc cập nhật mốc kỹ thuật.")
        return super().write(values)


class CareAnalysis(models.Model):
    _name = "vinamilk.care.analysis"
    _description = "Phân tích chu kỳ và cơ hội mua lại"
    _order = "date_to desc,id desc"
    _check_company_auto = True

    name = fields.Char("Kỳ phân tích", required=True, default="Cơ hội mua lại theo chu kỳ")
    company_id = fields.Many2one("res.company", string="Công ty", required=True, default=lambda s: s.env.company)
    date_from = fields.Date("Từ ngày", required=True, default=lambda s: date(2026, 6, 1))
    date_to = fields.Date("Ngày phân tích", required=True, default=lambda s: date(2026, 11, 30))
    min_orders = fields.Integer("Số ngày mua tối thiểu", required=True, default=3)
    conversion_window_days = fields.Integer("Cửa sổ ghi nhận mua lại (ngày)", required=True, default=30)
    state = fields.Selection([("draft", "Nháp"), ("done", "Đã tính")], string="Trạng thái", default="draft", required=True, readonly=True)
    calculated_at = fields.Datetime("Thời điểm tính", readonly=True)
    line_ids = fields.One2many("vinamilk.care.recommendation", "analysis_id", string="Cơ hội theo khách và nhóm sản phẩm")
    method_note = fields.Text("Nguồn và phương pháp", readonly=True)

    @api.constrains("date_from", "date_to", "min_orders", "conversion_window_days")
    def _check_inputs(self):
        for item in self:
            if item.date_from > item.date_to:
                raise ValidationError("Ngày đầu kỳ phải trước hoặc bằng ngày phân tích.")
            if not 3 <= item.min_orders <= 100:
                raise ValidationError("Dùng ít nhất 3 ngày mua khác nhau để quan sát chu kỳ.")
            if not 1 <= item.conversion_window_days <= 365:
                raise ValidationError("Cửa sổ mua lại phải từ 1 đến 365 ngày.")

    def _check_manager(self):
        self.check_access("write")
        if not self.env.su and not self.env.user.has_group(MANAGER):
            raise AccessError("Cần quyền quản lý để lập phân tích mua lại.")

    def write(self, vals):
        if {"company_id", "date_from", "date_to", "min_orders", "conversion_window_days"}.intersection(vals) and any(r.state == "done" for r in self):
            raise UserError("Tạo kỳ phân tích mới khi muốn thay đổi các đầu vào đã chốt.")
        return super().write(vals)

    def action_compute(self):
        self._check_manager()
        for report in self:
            self.env.cr.execute("SELECT id FROM vinamilk_care_analysis WHERE id=%s FOR UPDATE", (report.id,))
            if report.state != "draft":
                raise UserError("Kỳ đã tính được giữ nguyên. Tạo kỳ mới để cập nhật dữ liệu.")
            report._calculate()
        return True

    def _calculate(self):
        self._check_inputs()
        start = datetime.combine(self.date_from, time.min, VN).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        stop = datetime.combine(self.date_to + timedelta(days=1), time.min, VN).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        orders = self.env["sale.order"].search([("company_id", "=", self.company_id.id), ("state", "in", ["sale", "done"]), ("date_order", ">=", start), ("date_order", "<", stop)])
        groups = defaultdict(lambda: {"dates": set(), "orders": set(), "owner": False})
        for order in orders:
            categories = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment and l.product_uom_qty > 0 and l.product_id).product_id.categ_id
            for category in categories:
                bucket = groups[(order.partner_id.id, category.id)]
                bucket["dates"].add(vietnam_day(order.date_order))
                bucket["orders"].add(order.id)
                if not bucket["owner"]:
                    bucket["owner"] = order.user_id.id
        preferences = {p.partner_id.id: p for p in self.env["vinamilk.care.preference"].search([("company_id", "=", self.company_id.id)])}
        vals = []
        for (partner, category), bucket in groups.items():
            days = sorted(bucket["dates"])
            pref = preferences.get(partner)
            override = pref.cycle_override_days if pref else 0
            enough = len(days) >= self.min_orders
            cycle = override or (median([(b-a).days for a, b in zip(days, days[1:])]) if enough else 0)
            expected = days[-1] + timedelta(days=math.ceil(cycle)) if cycle else False
            vals.append({"analysis_id": self.id, "partner_id": partner, "category_id": category,
                         "owner_id": pref.owner_id.id if pref else bucket["owner"] or self.env.uid,
                         "purchase_count": len(days), "cycle_days": cycle,
                         "cycle_basis": "override" if override else "observed" if enough else "insufficient",
                         "last_purchase_date": days[-1], "expected_date": expected,
                         "days_overdue": max(0, (self.date_to-expected).days) if expected else 0,
                         "order_ids": [Command.set(sorted(bucket["orders"]))]})
        rows = self.env["vinamilk.care.recommendation"].create(vals)
        rows._refresh_eligibility(self.date_to)
        self.write({"state": "done", "calculated_at": fields.Datetime.now(), "method_note":
                    "Đơn xác nhận, số lượng dương; loại đơn hủy/nháp và tiền ứng trước. Kỳ theo ngày Việt Nam. "
                    "Mỗi khách và danh mục sản phẩm hiện có: gộp các đơn cùng ngày thành một ngày mua, "
                    "chu kỳ là trung vị khoảng cách giữa các ngày mua. Chỉ suy ra khi đủ lịch sử; "
                    "chu kỳ điều chỉnh phải có căn cứ. Không sửa danh mục sản phẩm nguồn. "
                    "Đề xuất là ảnh chụp tại ngày phân tích; khi giao việc luôn kiểm tra lại lựa chọn nhận chăm sóc, "
                    "khiếu nại chất lượng, hài lòng và tần suất hiện tại. Chưa xác nhận đồng ý thì không giao lời mời mua. "
                    "Đơn mua lại sau liên hệ là liên hệ quan sát, không chứng minh quan hệ nhân quả."})

    def action_results(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.actions"]._for_xml_id("vinamilk_crm_helpdesk.care_recommendation_action")
        action["domain"] = [("analysis_id", "=", self.id)]
        return action


class CareRecommendation(models.Model):
    _name = "vinamilk.care.recommendation"
    _description = "Đề xuất chăm sóc theo chu kỳ mua"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "days_overdue desc,partner_id,id"
    _rec_name = "partner_id"
    _check_company_auto = True

    analysis_id = fields.Many2one("vinamilk.care.analysis", string="Kỳ phân tích", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="analysis_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", string="Khách hàng", required=True, check_company=True, ondelete="restrict", index=True)
    category_id = fields.Many2one("product.category", string="Nhóm sản phẩm hiện có", required=True)
    owner_id = fields.Many2one("res.users", string="Người phụ trách", required=True, check_company=True, index=True)
    last_purchase_date = fields.Date("Ngày mua gần nhất", readonly=True)
    purchase_count = fields.Integer("Số ngày mua khác nhau", readonly=True)
    cycle_days = fields.Float("Chu kỳ (ngày)", readonly=True)
    cycle_basis = fields.Selection([("observed", "Trung vị lịch sử"), ("override", "Nhân viên điều chỉnh có căn cứ"), ("insufficient", "Chưa đủ lịch sử")], string="Cơ sở chu kỳ", required=True)
    expected_date = fields.Date("Ngày dự kiến mua lại", readonly=True)
    days_overdue = fields.Integer("Số ngày quá chu kỳ tại kỳ phân tích", readonly=True)
    eligible = fields.Boolean("Có thể giao chăm sóc", readonly=True)
    state = fields.Selection([("draft", "Nháp"), ("proposed", "Đến kỳ chăm sóc"), ("contacted", "Đã liên hệ"), ("converted", "Có đơn mua lại"), ("blocked", "Ưu tiên dịch vụ / giới hạn liên hệ"), ("insufficient", "Chưa đủ lịch sử"), ("not_due", "Chưa đến kỳ")], string="Trạng thái", required=True, default="draft", readonly=True, index=True)
    block_reason = fields.Text("Căn cứ và điều kiện chăm sóc", readonly=True)
    order_ids = fields.Many2many("sale.order", string="Đơn làm căn cứ", readonly=True, check_company=True)
    activity_id = fields.Many2one("mail.activity", string="Hoạt động đã giao", readonly=True, ondelete="set null")
    contacted_at = fields.Datetime("Thời điểm xác nhận đã liên hệ", readonly=True, index=True)
    completed_at = fields.Datetime("Thời điểm hoàn tất", readonly=True)
    outcome_note = fields.Text("Nội dung và kết quả liên hệ")
    conversion_candidate_id = fields.Many2one("sale.order", string="Đơn mua lại cần đối chiếu", check_company=True)
    conversion_order_id = fields.Many2one("sale.order", string="Đơn mua lại đã ghi nhận", readonly=True, check_company=True, ondelete="restrict")
    conversion_amount = fields.Monetary("Doanh thu nhóm sản phẩm mua lại", readonly=True, groups=MANAGER)

    _sql_constraints = [
        ("analysis_customer_category_unique", "unique(analysis_id,partner_id,category_id)", "Một khách và nhóm sản phẩm chỉ có một dòng trong kỳ."),
        ("conversion_order_unique", "unique(conversion_order_id)", "Một đơn chỉ được ghi nhận cho một lần chăm sóc."),
    ]

    def _check_operator(self):
        self.check_access("write")
        if not self.env.su and not self.env.user.has_group(MANAGER) and any(r.owner_id != self.env.user for r in self):
            raise AccessError("Chỉ người phụ trách hoặc quản lý được xử lý đề xuất.")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self.env.user.has_group(MANAGER):
            raise AccessError("Đề xuất được tạo từ kỳ phân tích của quản lý.")
        return super().create(vals_list)

    def write(self, vals):
        self._check_operator()
        editable = {"outcome_note", "conversion_candidate_id"}
        if set(vals) - editable:
            raise UserError("Dùng các nút nghiệp vụ; dữ liệu phân tích và mốc liên hệ được giữ nguyên.")
        if any(r.state == "converted" for r in self):
            raise UserError("Lần chăm sóc đã ghi nhận mua lại được giữ nguyên để đối chiếu.")
        return super().write(vals)

    def unlink(self):
        if any(r.activity_id or r.contacted_at or r.conversion_order_id for r in self):
            raise UserError("Không xóa đề xuất đã giao việc hoặc đã liên hệ.")
        return super().unlink()

    def _eligibility(self, as_of):
        self.ensure_one()
        if not self.expected_date:
            return "insufficient", "Chưa đủ ngày mua để suy ra chu kỳ và chưa có điều chỉnh có căn cứ."
        if self.expected_date > as_of:
            return "not_due", "Chưa đến ngày mua lại dự kiến."
        # Only the service/consent gate is elevated. It returns reasons, never
        # ticket content or financial data, and prevents a user's partial ticket
        # access from mistakenly permitting marketing while service is unresolved.
        pref = self.env["vinamilk.care.preference"].sudo().search([("company_id", "=", self.company_id.id), ("partner_id", "=", self.partner_id.id)], limit=1)
        if not pref or pref.consent != "allowed":
            return "blocked", "Chưa xác nhận đồng ý nhận chăm sóc." if not pref or pref.consent == "unknown" else "Khách đã từ chối nhận chăm sóc."
        quality = self.env.ref("vinamilk_crm_helpdesk.category_quality", raise_if_not_found=False)
        tickets = self.env["helpdesk.ticket"].sudo().search([("company_id", "=", self.company_id.id), ("partner_id", "=", self.partner_id.id), ("active", "=", True)])
        if quality and tickets.filtered(lambda t: t.category_id == quality and not t.closed):
            return "blocked", "Còn khiếu nại chất lượng chưa đóng: ưu tiên phục hồi dịch vụ."
        closed = tickets.filtered(lambda t: t.closed)
        cases = self.env["vinamilk.recovery.case"].sudo().search([("ticket_id", "in", closed.ids)])
        if cases:
            case = cases.sorted(lambda c: (c.resolved_at or c.ticket_id.closed_date or c.ticket_id.last_stage_update or c.create_date, c.id), reverse=True)[0]
            if case.satisfaction_score < 4 or not case.feedback_at:
                return "blocked", "Cần khảo sát sau xử lý; chỉ mời mua lại khi đã ghi nhận hài lòng từ 4/5."
        if quality and closed.filtered(lambda t: t.category_id == quality and t.id not in cases.ticket_id.ids):
            return "blocked", "Có lịch sử khiếu nại chất lượng chưa có khảo sát xác nhận: ưu tiên phục hồi trải nghiệm."
        pending = pref.pending_recommendation_id
        if pending and pending != self and pending.activity_id:
            return "blocked", "Đã có lịch chăm sóc đang chờ cho khách hàng."
        cutoff = datetime.combine(as_of - timedelta(days=pref.contact_interval_days), time.min, VN).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        if pref.last_contact_at and pref.last_contact_at >= cutoff:
            return "blocked", "Chưa đủ khoảng cách tối thiểu từ lần liên hệ gần nhất."
        other = self.sudo().search([("company_id", "=", self.company_id.id), ("partner_id", "=", self.partner_id.id), ("id", "!=", self.id), "|", ("contacted_at", ">=", cutoff), ("activity_id", "!=", False)], limit=1)
        if other:
            return "blocked", "Đã có lịch chăm sóc đang chờ hoặc vừa liên hệ trong khoảng giới hạn."
        return "proposed", "Đã đến chu kỳ, khách đồng ý nhận chăm sóc và đã qua kiểm tra dịch vụ/tần suất."

    def _refresh_eligibility(self, as_of):
        for item in self.filtered(lambda r: not r.contacted_at and not r.conversion_order_id):
            state, reason = item._eligibility(as_of)
            super(CareRecommendation, item).write({"state": state, "eligible": state == "proposed", "block_reason": reason})

    def action_recheck(self):
        self._check_operator()
        self._refresh_eligibility(fields.Date.context_today(self.with_context(tz="Asia/Ho_Chi_Minh")))
        return True

    def action_schedule(self):
        self._check_operator()
        for item in self:
            # Serialize all schedules for this customer, including distinct
            # analyses/categories. A fresh retry sees the winner's activity.
            pref = self.env["vinamilk.care.preference"].sudo().search([("company_id", "=", item.company_id.id), ("partner_id", "=", item.partner_id.id)], limit=1)
            if pref:
                self.env.cr.execute("SELECT id FROM vinamilk_care_preference WHERE id=%s FOR UPDATE", (pref.id,))
            if item.contacted_at:
                raise UserError("Lần chăm sóc đã được xác nhận liên hệ.")
            if item.activity_id:
                continue
            item._refresh_eligibility(fields.Date.context_today(item.with_context(tz="Asia/Ho_Chi_Minh")))
            if not item.eligible:
                raise UserError(item.block_reason)
            activity_type = self.env.ref("vinamilk_crm_helpdesk.care_repurchase_activity")
            activity = item.with_context(mail_activity_quick_update=True, mail_notify_force_send=False).activity_schedule(
                activity_type_id=activity_type.id, summary="Nhắc mua lại · " + item.partner_id.display_name,
                note="Đối chiếu lịch sử mua và lựa chọn nhận chăm sóc trước khi liên hệ.",
                date_deadline=fields.Date.context_today(item), user_id=item.owner_id.id,
            )
            super(CareRecommendation, item).write({"activity_id": activity.id})
            # Updating the unique preference row also makes concurrent requests
            # retry under PostgreSQL repeatable-read, rather than both scheduling.
            pref._set_contact_slot({"pending_recommendation_id": item.id})
        return True

    def action_contact_done(self):
        self._check_operator()
        for item in self:
            self.env.cr.execute("SELECT id FROM vinamilk_care_recommendation WHERE id=%s FOR UPDATE", (item.id,))
            if item.contacted_at or not item.activity_id:
                raise UserError("Cần có hoạt động đã giao và chưa xác nhận liên hệ.")
            if not (item.outcome_note or "").strip():
                raise ValidationError("Ghi nội dung và kết quả thực tế trước khi xác nhận đã liên hệ.")
            state, reason = item._eligibility(fields.Date.context_today(item.with_context(tz="Asia/Ho_Chi_Minh")))
            if state != "proposed":
                raise UserError(reason)
            item.activity_id.action_feedback(feedback=item.outcome_note)
            pref = self.env["vinamilk.care.preference"].sudo().search([("company_id", "=", item.company_id.id), ("partner_id", "=", item.partner_id.id)], limit=1)
            pref._set_contact_slot({"last_contact_at": fields.Datetime.now(), "pending_recommendation_id": False})
            super(CareRecommendation, item).write({"state": "contacted", "eligible": False, "activity_id": False,
                                                   "contacted_at": fields.Datetime.now(), "completed_at": fields.Datetime.now()})
        return True

    def action_link_conversion(self):
        self._check_operator()
        if not self.env.su and not self.env.user.has_group(MANAGER):
            raise AccessError("Quản lý đối chiếu và ghi nhận đơn mua lại.")
        for item in self:
            self.env.cr.execute("SELECT id FROM vinamilk_care_recommendation WHERE id=%s FOR UPDATE", (item.id,))
            order = item.conversion_candidate_id
            if item.conversion_order_id:
                raise UserError("Lần chăm sóc đã có đơn mua lại được chốt.")
            if not item.contacted_at or not order:
                raise ValidationError("Chọn đơn mua lại sau khi đã xác nhận liên hệ.")
            order.check_access("read")
            if order.company_id != item.company_id or order.partner_id != item.partner_id or order.state not in ("sale", "done"):
                raise ValidationError("Đơn phải đã xác nhận, đúng khách và công ty.")
            if not item.contacted_at < order.date_order <= item.contacted_at + timedelta(days=item.analysis_id.conversion_window_days):
                raise ValidationError("Ngày đơn phải sau liên hệ và nằm trong cửa sổ ghi nhận mua lại.")
            lines = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment and l.product_uom_qty > 0 and l.product_id.categ_id == item.category_id)
            if not lines:
                raise ValidationError("Đơn không có nhóm sản phẩm của đề xuất chăm sóc.")
            amount = order.currency_id._convert(sum(lines.mapped("price_subtotal")), item.currency_id, item.company_id, vietnam_day(order.date_order))
            super(CareRecommendation, item).write({"state": "converted", "conversion_order_id": order.id,
                                                   "conversion_amount": amount, "eligible": False})
        return True

    def action_orders(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": "Đơn làm căn cứ chu kỳ", "res_model": "sale.order", "view_mode": "list,form", "domain": [("id", "in", self.order_ids.ids)]}

    def action_preference(self):
        self.ensure_one()
        self.check_access("read")
        pref = self.env["vinamilk.care.preference"].search([("partner_id", "=", self.partner_id.id), ("company_id", "=", self.company_id.id)], limit=1)
        return {"type": "ir.actions.act_window", "name": "Lựa chọn nhận chăm sóc", "res_model": "vinamilk.care.preference", "view_mode": "form", "res_id": pref.id or False, "context": {"default_partner_id": self.partner_id.id, "default_company_id": self.company_id.id, "default_owner_id": self.owner_id.id}}
