import math

from psycopg2 import errorcodes, errors

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class SnapshotCaptureRetry(errors.SerializationFailure):
    """Provide the SQLSTATE expected by Odoo's transaction retry logger."""

    @property
    def pgcode(self):
        return errorcodes.SERIALIZATION_FAILURE


class SaleCost(models.Model):
    _name = "vinamilk.sale.cost"
    _description = "Vinamilk sales line cost snapshot"
    _check_company_auto = True

    line_id = fields.Many2one(
        "sale.order.line", required=True, readonly=True, ondelete="cascade",
        index=True, check_company=True,
    )
    company_id = fields.Many2one(related="line_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    product_id = fields.Many2one(
        "product.product", required=True, readonly=True, check_company=True,
    )
    uom_id = fields.Many2one("uom.uom", required=True, readonly=True)
    unit_cost = fields.Monetary(
        required=True, currency_field="currency_id",
        help="Estimated cost in the company's currency per sales line unit of measure.",
    )
    cost_basis = fields.Selection(
        [("source_estimate", "Historical source estimate"),
         ("standard_snapshot", "Product cost captured at confirmation")],
        required=True, default="standard_snapshot",
    )
    captured_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    source_workbook_sha256 = fields.Char(readonly=True)

    _sql_constraints = [
        ("company_line_unique", "unique(company_id, line_id)",
         "A sales line can have only one cost snapshot in its company."),
    ]

    @api.constrains("unit_cost")
    def _check_unit_cost(self):
        for snapshot in self:
            if not math.isfinite(snapshot.unit_cost) or snapshot.unit_cost < 0:
                raise ValidationError("Unit cost must be finite and nonnegative.")

    @api.constrains("line_id", "company_id", "product_id", "uom_id")
    def _check_source_line(self):
        for snapshot in self:
            line = snapshot.line_id
            if (snapshot.company_id != line.company_id
                    or snapshot.product_id != line.product_id
                    or snapshot.uom_id != line.product_uom):
                raise ValidationError(
                    "Cost snapshot must match its sales line company, product and unit."
                )


class SaleOrderValueCost(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        result = super().action_confirm()
        self.order_line._ensure_value_costs()
        return result


class SaleOrderLineValueCost(models.Model):
    _inherit = "sale.order.line"

    def _ensure_value_costs(self, refresh=False):
        """Capture technical costs after checking access to the source documents."""
        if not self:
            return True
        self.check_access("read")
        if not (self.env.user.has_group("sales_team.group_sale_salesman")
                or self.env.user.has_group("vinamilk_crm_helpdesk.group_value_manager")):
            raise AccessError("Only Sales users or customer value managers may capture costs.")
        if self.company_id - self.env.companies:
            raise AccessError("Sales line company is outside the allowed companies.")
        lines = self.filtered(lambda line: line.state == "sale" and line.product_id and not line.display_type)
        # Only the private snapshot model is elevated. Source lines and products
        # retain the caller's access rules, and this method returns no cost data.
        snapshots = self.env["vinamilk.sale.cost"].sudo()
        existing = {snapshot.line_id.id: snapshot for snapshot in snapshots.search([
            ("line_id", "in", lines.ids),
            ("company_id", "in", self.env.companies.ids),
        ])}
        for line in lines:
            snapshot = existing.get(line.id)
            if snapshot and not refresh:
                continue
            product = line.product_id.with_company(line.company_id)
            values = {
                "product_id": product.id,
                "uom_id": line.product_uom.id,
                "unit_cost": product.uom_id._compute_price(product.standard_price, line.product_uom),
                "cost_basis": "standard_snapshot",
                "captured_at": fields.Datetime.now(),
                "source_workbook_sha256": False,
            }
            if snapshot:
                snapshot.write(values)
            else:
                try:
                    with self.env.cr.savepoint():
                        snapshots.create(dict(values, line_id=line.id))
                except errors.UniqueViolation as conflict:
                    if conflict.diag.constraint_name != "vinamilk_sale_cost_company_line_unique":
                        raise
                    # A repeatable-read transaction cannot see the concurrent
                    # winner. Retry the request with a fresh database snapshot.
                    raise SnapshotCaptureRetry("Concurrent sales cost capture; retry the transaction.") from conflict
        return True

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(lambda line: line.state == "sale")._ensure_value_costs()
        return lines

    def write(self, values):
        old_products = {}
        if {"product_id", "product_uom"} & values.keys():
            old_products = {line.id: (line.product_id.id, line.product_uom.id) for line in self}
        result = super().write(values)
        changed = self.filtered(lambda line: line.id in old_products and
                                old_products[line.id] != (line.product_id.id, line.product_uom.id))
        changed.filtered(lambda line: line.state == "sale")._ensure_value_costs(refresh=True)
        return result
