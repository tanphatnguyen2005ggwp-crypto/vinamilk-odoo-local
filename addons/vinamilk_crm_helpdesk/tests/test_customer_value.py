from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestCustomerValue(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({
            "name": "Customer Value Test Company",
            "currency_id": cls.env.ref("base.VND").id,
        })
        cls.E = cls.env["res.partner"].with_company(cls.company).with_context(
            tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
            mail_notify_force_send=False, mail_auto_subscribe_no_notify=True,
            no_reset_password=True, allowed_company_ids=cls.company.ids,
        ).env
        cls.partner = cls.E["res.partner"].create({"name": "Value Test Customer"})
        cls.other_partner = cls.E["res.partner"].create({"name": "Other Value Customer"})
        cls.product = cls.E["product.product"].create({
            "name": "Value Test Product", "type": "consu",
            "uom_id": cls.env.ref("uom.product_uom_unit").id,
            "uom_po_id": cls.env.ref("uom.product_uom_unit").id,
            "list_price": 100, "standard_price": 40,
            "taxes_id": [Command.clear()], "supplier_taxes_id": [Command.clear()],
        })
        cls.pricelist = cls.E["product.pricelist"].create({
            "name": "Value Test VND", "currency_id": cls.company.currency_id.id,
            "company_id": cls.company.id,
        })
        cls.activity_type = cls.E["mail.activity.type"].create({
            "name": "Value Test Call", "res_model": "res.partner",
        })
        cls.rate = cls.E["vinamilk.cost.rate"].create({
            "name": "Test 1000 VND per minute", "company_id": cls.company.id,
            "monthly_cost_pool": 12000000, "practical_capacity_minutes": 12000,
        })
        cls.small_rate = cls.E["vinamilk.cost.rate"].create({
            "name": "Test 1 VND per minute", "company_id": cls.company.id,
            "monthly_cost_pool": 12000, "practical_capacity_minutes": 12000,
        })
        user_values = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
            "notification_type": "inbox", "tz": "Asia/Ho_Chi_Minh",
        }
        groups = "base.group_user,vinamilk_crm_helpdesk.group_value_user"
        cls.worker = new_test_user(cls.E, login="value_test_worker", groups=groups, **user_values)
        cls.other_worker = new_test_user(cls.E, login="value_test_other_worker", groups=groups, **user_values)
        cls.manager = new_test_user(
            cls.E, login="value_test_manager",
            groups="base.group_user,sales_team.group_sale_manager,vinamilk_crm_helpdesk.group_value_manager",
            **user_values,
        )

    def _cost_values(self, **overrides):
        values = {
            "name": "Test customer service", "company_id": self.company.id,
            "partner_id": self.partner.id, "activity_type_id": self.activity_type.id,
            "date": "2026-11-15", "costing_basis": "time_abc",
            "duration_minutes": 20, "rate_id": self.rate.id,
        }
        values.update(overrides)
        return values

    def _cost(self, **overrides):
        return self.E["vinamilk.service.cost"].create(self._cost_values(**overrides))

    def _order(self, state="sale", day="2026-11-15 00:00:00", quantity=2, price=100, **overrides):
        line_values = {
            "product_id": self.product.id, "product_uom": self.product.uom_id.id,
            "product_uom_qty": quantity, "price_unit": price, "tax_id": [Command.clear()],
        }
        unit = overrides.pop("product_uom", None)
        if unit:
            line_values["product_uom"] = unit.id
        values = {
            "partner_id": self.partner.id, "company_id": self.company.id,
            "user_id": self.manager.id, "pricelist_id": self.pricelist.id,
            "date_order": day, "order_line": [Command.create(line_values)],
        }
        values.update(overrides)
        order = self.E["sale.order"].create(values)
        order.write({"state": state, "date_order": day})
        if state == "sale":
            order.order_line._ensure_value_costs()
        return order

    def _analysis(self, **overrides):
        values = {
            "name": "Test November Value", "company_id": self.company.id,
            "date_from": "2026-11-01", "date_to": "2026-11-30",
            "partner_ids": [Command.set(self.partner.ids)],
            "horizon_months": 12, "monthly_retention": 1, "annual_discount_rate": 0,
        }
        values.update(overrides)
        analysis = self.E["vinamilk.value.analysis"].create(values)
        analysis.action_compute()
        return analysis

    def test_time_abc_and_completed_rate_snapshot(self):
        cost = self._cost(direct_cost=5000, recovery_cost=3000)
        self.assertEqual(cost.total_cost, 28000)
        cost.action_done()
        self.assertEqual(cost.labor_cost, 20000)
        self.rate.write({"monthly_cost_pool": 24000000})
        self.assertEqual(cost.rate_per_minute, 1000)
        self.assertEqual(cost.total_cost, 28000)
        fresh = self._cost()
        fresh.action_done()
        self.assertEqual(fresh.total_cost, 40000)

    def test_completed_manual_cost_requires_manager_reset(self):
        cost = self._cost()
        cost.action_done()
        with self.assertRaises(UserError):
            cost.write({"duration_minutes": 30})
        with self.assertRaises(UserError):
            cost.unlink()
        cost.with_user(self.manager).action_reset_draft()
        cost.write({"duration_minutes": 30})
        cost.action_done()
        self.assertEqual(cost.total_cost, 30000)

    def test_imported_total_is_not_repriced(self):
        cost = self._cost(
            costing_basis="legacy_total", rate_id=False, source_code="CS-TEST-01",
            recorded_total=25000, state="done",
        )
        self.rate.write({"monthly_cost_pool": 36000000})
        self.assertEqual(cost.total_cost, 25000)
        self.assertEqual(cost.labor_cost, 0)
        with self.assertRaises(UserError):
            cost.write({"recorded_total": 1})
        with self.assertRaises(UserError):
            cost.action_reset_draft()
        with self.assertRaises(UserError):
            cost.unlink()

    @mute_logger("odoo.sql_db")
    def test_source_code_unique_per_company(self):
        values = self._cost_values(
            costing_basis="legacy_total", rate_id=False, source_code="CS-UNIQUE",
            recorded_total=25000, state="done",
        )
        self.E["vinamilk.service.cost"].create(values)
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.E["vinamilk.service.cost"].create(values)

    def test_mixed_legacy_and_abc_components_rejected(self):
        for extra in ({"direct_cost": 1}, {"recovery_cost": 1}, {"rate_id": self.rate.id}):
            with self.subTest(extra=extra), self.assertRaises(ValidationError), self.cr.savepoint():
                values = {"costing_basis": "legacy_total", "rate_id": False, "recorded_total": 50}
                values.update(extra)
                self._cost(**values)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._cost(recorded_total=50)

    def test_worker_owns_cost_and_cannot_forge_source(self):
        model = self.E["vinamilk.service.cost"].with_user(self.worker)
        cost = model.create(self._cost_values())
        cost.write({"duration_minutes": 25})
        with self.assertRaises(AccessError):
            cost.with_user(self.other_worker).write({"duration_minutes": 1})
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.create(self._cost_values(user_id=self.other_worker.id))
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.create(self._cost_values(source_code="CS-FORGED"))
        cost.action_done()
        with self.assertRaises(AccessError):
            cost.action_reset_draft()

    def test_state_and_snapshot_cannot_be_written_directly(self):
        cost = self._cost()
        with self.assertRaises(UserError):
            cost.write({"state": "done"})
        with self.assertRaises(UserError):
            cost.write({"rate_per_minute": 1})
        with self.assertRaises(UserError), self.cr.savepoint():
            self._cost(state="done")
        with self.assertRaises(ValidationError):
            self._cost(rate_id=False).action_done()

    def test_cross_customer_links_rejected(self):
        other_order = self._order(partner_id=self.other_partner.id)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._cost(order_id=other_order.id)
        team = self.E["helpdesk.ticket.team"].create({
            "name": "Test Value Helpdesk", "company_id": self.company.id,
        })
        ticket = self.E["helpdesk.ticket"].create({
            "name": "Test linked customer", "description": "Test only",
            "partner_id": self.other_partner.id, "team_id": team.id,
            "company_id": self.company.id,
        })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._cost(ticket_id=ticket.id)
        own_order = self._order()
        ticket.write({"partner_id": self.partner.id})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._cost(ticket_id=ticket.id, order_id=own_order.id)

    def test_cross_company_policy_rejected(self):
        company = self.E["res.company"].create({
            "name": "Other Cost Company", "currency_id": self.company.currency_id.id,
        })
        rate = self.E["vinamilk.cost.rate"].create({
            "name": "Other company policy", "company_id": company.id,
            "monthly_cost_pool": 100, "practical_capacity_minutes": 100,
        })
        with self.assertRaises(UserError), self.cr.savepoint():
            self._cost(rate_id=rate.id)

    def test_invalid_rates_and_nonfinite_costs_rejected(self):
        for capacity in (0, -1, float("inf"), float("nan")):
            with self.subTest(capacity=capacity), self.assertRaises(ValidationError), self.cr.savepoint():
                self.rate.write({"practical_capacity_minutes": capacity})
        for pool in (-1, float("inf"), float("nan")):
            with self.subTest(pool=pool), self.assertRaises(ValidationError), self.cr.savepoint():
                self.rate.write({"monthly_cost_pool": pool})
        for field_name in ("duration_minutes", "direct_cost", "recovery_cost"):
            for value in (-1, float("inf"), float("nan")):
                with self.subTest(field=field_name, value=value), self.assertRaises(ValidationError), self.cr.savepoint():
                    self._cost(**{field_name: value})
                with self.subTest(operation="write", field=field_name, value=value), self.assertRaises(ValidationError), self.cr.savepoint():
                    self._cost().write({field_name: value})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.E["vinamilk.service.cost"].with_context(default_direct_cost=float("inf")).create(
                self._cost_values()
            )

    def test_contribution_and_clv_reconcile(self):
        self._order()
        cost = self._cost(rate_id=self.small_rate.id, direct_cost=5, recovery_cost=3)
        cost.action_done()
        analysis = self._analysis()
        line = analysis.line_ids
        self.assertEqual(analysis.observed_months, 1)
        self.assertEqual(line.revenue, 200)
        self.assertEqual(line.cogs, 80)
        self.assertEqual(line.service_cost, 28)
        self.assertEqual(line.contribution, 92)
        self.assertEqual(line.workbook_net, 172)
        self.assertEqual(line.cost_per_order, 28)
        self.assertEqual(line.clv_forecast, 1104)
        self.assertEqual(line.forecast_status, "ready")
        self.assertEqual(analysis.total_contribution, 92)
        self.assertEqual(analysis.total_forecast, 1104)
        self.assertEqual(self.partner.value_contribution, 92)
        analysis.action_compute()
        self.assertEqual(len(analysis.line_ids), 1)
        self.assertEqual(analysis.total_forecast, 1104)

    def test_draft_cancelled_and_out_of_period_rows_excluded(self):
        self._order()
        self._order(state="draft", price=9999)
        self._order(state="cancel", price=9999)
        self._order(day="2026-12-01 00:00:00", price=9999)
        self._cost(rate_id=self.small_rate.id, direct_cost=9999)
        cancelled = self._cost(rate_id=self.small_rate.id, direct_cost=9999)
        cancelled.action_cancel()
        outside = self._cost(rate_id=self.small_rate.id, date="2026-12-01")
        outside.action_done()
        analysis = self._analysis()
        self.assertEqual(analysis.line_ids.order_count, 1)
        self.assertEqual(analysis.total_revenue, 200)
        self.assertEqual(analysis.total_service_cost, 0)

    def test_period_uses_vietnam_midnight(self):
        self._order(day="2026-10-31 17:00:00", quantity=1)
        self._order(day="2026-11-30 16:59:59", quantity=1)
        self._order(day="2026-10-31 16:59:59", price=9999)
        self._order(day="2026-11-30 17:00:00", price=9999)
        analysis = self._analysis()
        self.assertEqual(analysis.line_ids.order_count, 2)
        self.assertEqual(analysis.total_revenue, 200)

    def test_no_sales_shows_insufficient_history(self):
        cost = self._cost(rate_id=self.small_rate.id, duration_minutes=10)
        cost.action_done()
        line = self._analysis().line_ids
        self.assertEqual(line.order_count, 0)
        self.assertEqual(line.forecast_status, "insufficient")
        self.assertEqual(line.contribution, -10)
        self.assertEqual(line.clv_forecast, 0)

    def test_negative_contribution_is_not_clamped(self):
        self._order(quantity=1)
        cost = self._cost(rate_id=self.small_rate.id, duration_minutes=90)
        cost.action_done()
        line = self._analysis().line_ids
        self.assertEqual(line.contribution, -30)
        self.assertEqual(line.clv_forecast, -360)

    def test_estimated_cogs_survive_product_cost_change(self):
        order = self._order()
        self.product.write({"standard_price": 70})
        analysis = self._analysis()
        self.assertEqual(analysis.total_cogs, 80)
        snapshot = self.E["vinamilk.sale.cost"].search([("line_id", "in", order.order_line.ids)])
        self.assertEqual(len(snapshot), 1)
        self.assertEqual(snapshot.unit_cost, 40)

    def test_cost_snapshot_converts_sales_uom(self):
        self._order(quantity=2, price=1200, product_uom=self.E.ref("uom.product_uom_dozen"))
        analysis = self._analysis()
        self.assertEqual(analysis.total_revenue, 2400)
        self.assertEqual(analysis.total_cogs, 960)

    def test_financial_results_and_policy_write_are_manager_only(self):
        self._order()
        analysis = self._analysis()
        with self.assertRaises(AccessError):
            analysis.line_ids.with_user(self.worker).read(["contribution"])
        with self.assertRaises(AccessError):
            self.partner.with_user(self.worker).read(["value_contribution"])
        with self.assertRaises(AccessError):
            self.rate.with_user(self.worker).write({"monthly_cost_pool": 1})
        for field_name in ("monthly_cost_pool", "practical_capacity_minutes"):
            with self.subTest(field=field_name), self.assertRaises(AccessError):
                self.rate.with_user(self.worker).read([field_name])
        self.assertEqual(self.rate.with_user(self.worker).cost_per_minute, 1000)
        with self.assertRaises(AccessError):
            analysis.with_user(self.worker).action_compute()

    def test_analysis_input_validation_and_locked_period(self):
        analysis = self._analysis()
        with self.assertRaises(UserError):
            analysis.write({"monthly_retention": 0.5})
        analysis.action_draft()
        for field_name, invalid in (
            ("horizon_months", 0), ("horizon_months", 121),
            ("monthly_retention", -0.1), ("monthly_retention", 1.1),
            ("monthly_retention", float("nan")),
            ("annual_discount_rate", -0.1), ("annual_discount_rate", float("inf")),
        ):
            with self.subTest(field=field_name), self.assertRaises(ValidationError), self.cr.savepoint():
                analysis.write({field_name: invalid})
