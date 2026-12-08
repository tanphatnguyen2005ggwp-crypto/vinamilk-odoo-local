from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestDecisionReport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({
            "name": "Decision Report Test Co",
            "currency_id": cls.env.ref("base.VND").id,
        })
        cls.E = cls.env["res.partner"].with_company(cls.company).with_context(
            tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
            mail_notify_force_send=False, mail_auto_subscribe_no_notify=True,
            no_reset_password=True, allowed_company_ids=cls.company.ids,
        ).env
        user_opts = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
            "notification_type": "inbox",
            "tz": "Asia/Ho_Chi_Minh",
        }
        cls.manager = new_test_user(
            cls.E, login="dr_manager",
            groups="base.group_user,sales_team.group_sale_manager,helpdesk_mgmt.group_helpdesk_manager,vinamilk_crm_helpdesk.group_value_manager",
            **user_opts,
        )
        cls.worker = new_test_user(
            cls.E, login="dr_worker",
            groups="base.group_user,vinamilk_crm_helpdesk.group_value_user",
            **user_opts,
        )
        cls.source = cls.E["utm.source"].create({"name": "Test Hotline Source"})
        cls.partner = cls.E["res.partner"].create({"name": "Decision Customer"})
        cls.category = cls.E["product.category"].create({"name": "Sữa bột Test"})
        cls.product = cls.E["product.product"].create({
            "name": "Sữa bột Vinamilk Test",
            "type": "consu",
            "categ_id": cls.category.id,
            "uom_id": cls.env.ref("uom.product_uom_unit").id,
            "uom_po_id": cls.env.ref("uom.product_uom_unit").id,
            "list_price": 200000,
            "standard_price": 140000,
            "taxes_id": [Command.clear()],
            "supplier_taxes_id": [Command.clear()],
        })
        cls.pricelist = cls.E["product.pricelist"].create({
            "name": "DR Pricelist",
            "currency_id": cls.company.currency_id.id,
            "company_id": cls.company.id,
        })
        cls.rate = cls.E["vinamilk.cost.rate"].create({
            "name": "DR Rate",
            "company_id": cls.company.id,
            "monthly_cost_pool": 12000000,
            "practical_capacity_minutes": 12000,
        })

    def test_decision_report_computes_all_four_screens_and_enforces_access(self):
        lead = self.E["crm.lead"].create({
            "name": "Cơ hội sữa bột",
            "type": "opportunity",
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "source_id": self.source.id,
            "user_id": self.manager.id,
            "date_open": "2026-11-10 02:00:00",
        })
        lead.action_set_won()
        lead.write({"date_open": "2026-11-10 02:00:00"})

        for day in ("2026-09-10 03:00:00", "2026-09-25 03:00:00", "2026-10-10 03:00:00"):
            order = self.E["sale.order"].create({
                "partner_id": self.partner.id,
                "company_id": self.company.id,
                "user_id": self.manager.id,
                "opportunity_id": lead.id,
                "pricelist_id": self.pricelist.id,
                "date_order": day,
                "order_line": [Command.create({
                    "product_id": self.product.id,
                    "product_uom": self.product.uom_id.id,
                    "product_uom_qty": 1,
                    "price_unit": 200000,
                    "tax_id": [Command.clear()],
                })],
            })
            order.write({"state": "sale", "date_order": day})
            order.order_line._ensure_value_costs()

        act_type = self.env.ref("vinamilk_crm_helpdesk.activity_after_sale")
        cost = self.E["vinamilk.service.cost"].create({
            "name": "Chăm sóc tháng 11",
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "activity_type_id": act_type.id,
            "user_id": self.manager.id,
            "date": "2026-11-12",
            "costing_basis": "time_abc",
            "duration_minutes": 10,
            "rate_id": self.rate.id,
        })
        cost.action_done()

        team = self.E["helpdesk.ticket.team"].create({
            "name": "DR Helpdesk Team",
            "company_id": self.company.id,
        })
        self.E["helpdesk.ticket"].create({
            "name": "Ticket tháng 11",
            "description": "Kiểm tra báo cáo",
            "partner_id": self.partner.id,
            "team_id": team.id,
            "company_id": self.company.id,
            "vinamilk_received_at": "2026-11-15 04:00:00",
        })

        care = self.E["vinamilk.care.analysis"].with_user(self.manager).create({
            "name": "DR Care Analysis",
            "company_id": self.company.id,
            "date_from": "2026-09-01",
            "date_to": "2026-11-30",
            "min_orders": 3,
        })
        care.with_user(self.manager).action_compute()

        report = self.E["vinamilk.decision.report"].with_user(self.manager).create({
            "name": "Báo cáo thử nghiệm Q3-Q4",
            "company_id": self.company.id,
            "date_from": "2026-09-01",
            "date_to": "2026-11-30",
        })
        report.with_user(self.manager).action_compute()
        self.assertEqual(report.state, "done")
        self.assertEqual(report.total_revenue, 600000)
        self.assertEqual(report.total_cogs, 420000)
        self.assertEqual(report.total_service_cost, 10000)
        self.assertEqual(report.total_contribution, 170000)
        self.assertEqual(report.total_leads, 1)
        self.assertEqual(report.total_tickets, 1)
        self.assertEqual(
            set(report.line_ids.mapped("kind")),
            {"lead_source", "customer_value", "service_quality", "repurchase"},
        )

        for opener in ("action_lead_source", "action_customer_value", "action_service_quality", "action_repurchase"):
            act = getattr(report.with_user(self.manager), opener)()
            self.assertEqual(act["res_model"], "vinamilk.decision.line")

        with self.assertRaises(AccessError):
            report.with_user(self.worker).read(["total_revenue"])
