from datetime import date, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestRecoveryRepurchase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({
            "name": "Recovery & Repurchase Test Co",
            "currency_id": cls.env.ref("base.VND").id,
        })
        cls.E = cls.env["res.partner"].with_company(cls.company).with_context(
            tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
            mail_notify_force_send=False, mail_auto_subscribe_no_notify=True,
            no_reset_password=True, allowed_company_ids=cls.company.ids,
        ).env
        cls.calendar = cls.E["resource.calendar"].create({
            "name": "Test 40h Calendar",
            "company_id": cls.company.id,
        })
        user_opts = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
            "notification_type": "inbox",
            "tz": "Asia/Ho_Chi_Minh",
        }
        cls.manager = new_test_user(
            cls.E, login="rr_manager",
            groups="base.group_user,sales_team.group_sale_manager,helpdesk_mgmt.group_helpdesk_manager,vinamilk_crm_helpdesk.group_value_manager",
            **user_opts,
        )
        cls.cskh = new_test_user(
            cls.E, login="rr_cskh",
            groups="base.group_user,vinamilk_crm_helpdesk.group_order_reader,vinamilk_crm_helpdesk.group_value_user",
            **user_opts,
        )
        cls.team = cls.E["helpdesk.ticket.team"].create({
            "name": "Test Recovery Team",
            "company_id": cls.company.id,
            "user_ids": [Command.set([cls.manager.id, cls.cskh.id])],
        })
        cls.policy = cls.E["vinamilk.sla.policy"].create({
            "name": "Standard SLA Test",
            "company_id": cls.company.id,
            "calendar_id": cls.calendar.id,
            "response_hours": 4.0,
            "resolution_hours": 16.0,
            "reminder_hours": 1.0,
            "approval_limit": 100000.0,
            "escalation_user_id": cls.manager.id,
            "quality_threshold": 2,
            "quality_window_days": 30,
        })
        cls.rate = cls.E["vinamilk.cost.rate"].create({
            "name": "Test Rate 1000/min",
            "company_id": cls.company.id,
            "monthly_cost_pool": 12000000,
            "practical_capacity_minutes": 12000,
        })
        cls.category = cls.E["product.category"].create({"name": "Sữa tươi kiểm thử"})
        cls.product = cls.E["product.product"].create({
            "name": "Sữa tươi 100% Test",
            "type": "consu",
            "categ_id": cls.category.id,
            "uom_id": cls.env.ref("uom.product_uom_unit").id,
            "uom_po_id": cls.env.ref("uom.product_uom_unit").id,
            "list_price": 35000,
            "standard_price": 25000,
            "taxes_id": [Command.clear()],
            "supplier_taxes_id": [Command.clear()],
        })
        cls.pricelist = cls.E["product.pricelist"].create({
            "name": "RR Test Pricelist",
            "currency_id": cls.company.currency_id.id,
            "company_id": cls.company.id,
        })
        cls.partner = cls.E["res.partner"].create({"name": "Khách hàng kiểm thử"})
        cls.closed_stage = cls.E["helpdesk.ticket.stage"].search([("closed", "=", True)], limit=1)
        if not cls.closed_stage:
            cls.closed_stage = cls.E["helpdesk.ticket.stage"].create({"name": "Closed Test", "closed": True})

    def _create_order(self, order_dt, qty=2, user=None):
        order = self.E["sale.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "user_id": (user or self.manager).id,
            "pricelist_id": self.pricelist.id,
            "date_order": order_dt,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom": self.product.uom_id.id,
                "product_uom_qty": qty,
                "price_unit": 35000,
                "tax_id": [Command.clear()],
            })],
        })
        order.write({"state": "sale", "date_order": order_dt})
        order.order_line._ensure_value_costs()
        return order

    def test_sla_recovery_flow_and_compensation_four_eyes(self):
        ticket = self.E["helpdesk.ticket"].with_user(self.cskh).create({
            "name": "Giao thiếu 1 lốc sữa",
            "description": "Khách báo thiếu 1 lốc",
            "partner_id": self.partner.id,
            "team_id": self.team.id,
            "company_id": self.company.id,
            "user_id": self.cskh.id,
        })
        case = ticket.recovery_case_ids
        self.assertEqual(len(case), 1)
        self.assertTrue(case.monitoring_enabled)
        self.assertTrue(case.response_due and case.resolution_due)

        case.with_user(self.cskh).write({"response_note": "Đã gọi xin lỗi và xác nhận giao bù."})
        case.with_user(self.cskh).action_first_response()
        self.assertTrue(case.first_response_at)

        comp = self.E["vinamilk.recovery.compensation"].with_user(self.cskh).create({
            "name": "Giao bù 1 lốc sữa",
            "case_id": case.id,
            "amount": 35000,
            "type": "supplement",
            "reason": "Thiếu hàng khi giao",
        })
        comp.with_user(self.cskh).action_submit()
        self.assertEqual(comp.state, "submitted")

        with self.assertRaises(AccessError):
            comp.with_user(self.cskh).action_approve()

        # Manager self-approval check
        mgr_comp = self.E["vinamilk.recovery.compensation"].with_user(self.manager).create({
            "name": "Quà xin lỗi",
            "case_id": case.id,
            "amount": 20000,
            "type": "gift",
            "reason": "Chăm sóc thêm",
        })
        mgr_comp.with_user(self.manager).action_submit()
        with self.assertRaises(UserError):
            mgr_comp.with_user(self.manager).action_approve()

        comp.with_user(self.manager).action_approve()
        self.assertEqual(comp.state, "approved")
        comp.with_user(self.cskh).write({
            "rate_id": self.rate.id,
            "execution_note": "Đã giao bù biên bản BB-01",
        })
        comp.with_user(self.cskh).action_execute()
        self.assertEqual(comp.state, "executed")
        self.assertEqual(comp.cost_id.state, "done")
        self.assertEqual(comp.cost_id.recovery_cost, 35000)

        ticket.with_user(self.cskh).write({"stage_id": self.closed_stage.id})
        case.with_user(self.cskh).write({"resolution_note": "Khách đã nhận đủ hàng bù."})
        case.with_user(self.cskh).action_resolve()
        self.assertTrue(case.resolved_at)

        case.with_user(self.cskh).write({"satisfaction_score": 5, "feedback": "Rất hài lòng"})
        case.with_user(self.cskh).action_record_feedback()
        self.assertTrue(case.feedback_at)

    def test_quality_batch_alert_created_at_threshold(self):
        quality_cat = self.env.ref("vinamilk_crm_helpdesk.category_quality")
        other_partner = self.E["res.partner"].create({"name": "Khách hàng thứ 2"})
        for idx, partner in enumerate((self.partner, other_partner), 1):
            t = self.E["helpdesk.ticket"].with_user(self.cskh).create({
                "name": f"Phản ánh chất lượng #{idx}",
                "description": "Hộp móp/chua",
                "partner_id": partner.id,
                "team_id": self.team.id,
                "company_id": self.company.id,
                "category_id": quality_cat.id,
                "user_id": self.cskh.id,
            })
            t.recovery_case_ids.with_user(self.cskh).write({
                "product_id": self.product.id,
                "lot_code": " lot-2026-11a " if idx == 1 else "LOT-2026-11A",
            })
        alerts = self.E["vinamilk.quality.alert"].search([
            ("company_id", "=", self.company.id),
            ("product_id", "=", self.product.id),
            ("lot_code", "=", "LOT-2026-11A"),
        ])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.case_count, 2)

    def test_repurchase_cycle_consent_gate_and_conversion(self):
        today = fields.Date.context_today(self.E["res.partner"].with_context(tz="Asia/Ho_Chi_Minh"))
        d3 = today - timedelta(days=20)
        d2 = d3 - timedelta(days=15)
        d1 = d2 - timedelta(days=15)
        for d in (d1, d2, d3):
            self._create_order(f"{d:%Y-%m-%d} 03:00:00", user=self.cskh)

        analysis = self.E["vinamilk.care.analysis"].with_user(self.manager).create({
            "name": "Test Repurchase Cycle",
            "company_id": self.company.id,
            "date_from": d1 - timedelta(days=5),
            "date_to": today,
            "min_orders": 3,
            "conversion_window_days": 30,
        })
        analysis.with_user(self.manager).action_compute()
        rec = analysis.line_ids.filtered(lambda r: r.partner_id == self.partner)
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec.cycle_days, 15.0)
        self.assertEqual(rec.expected_date, d3 + timedelta(days=15))
        self.assertEqual(rec.state, "blocked")

        self.E["vinamilk.care.preference"].with_user(self.cskh).create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "owner_id": self.cskh.id,
            "consent": "allowed",
            "consent_note": "Khách đồng ý nhận nhắc lịch mua sữa",
            "contact_interval_days": 14,
        })
        rec.with_user(self.cskh).action_recheck()
        self.assertEqual(rec.state, "proposed")
        self.assertTrue(rec.eligible)

        rec.with_user(self.cskh).action_schedule()
        self.assertTrue(rec.activity_id)
        rec.with_user(self.cskh).write({"outcome_note": "Khách đặt mua lại 3 lốc sữa."})
        rec.with_user(self.cskh).action_contact_done()
        self.assertEqual(rec.state, "contacted")

        conv_dt = (fields.Datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        new_order = self._create_order(conv_dt, qty=3, user=self.manager)
        rec.with_user(self.manager).write({"conversion_candidate_id": new_order.id})
        rec.with_user(self.manager).action_link_conversion()
        self.assertEqual(rec.state, "converted")
        self.assertEqual(rec.conversion_order_id, new_order)
        self.assertEqual(rec.conversion_amount, 105000)
