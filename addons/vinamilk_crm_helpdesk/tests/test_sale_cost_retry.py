from unittest.mock import patch

from psycopg2 import errorcodes, errors

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestSaleCostRetry(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Snapshot retry customer"})
        cls.product = cls.env["product.product"].create({
            "name": "Snapshot retry product", "type": "consu", "standard_price": 40,
            "taxes_id": [Command.clear()], "supplier_taxes_id": [Command.clear()],
        })
        order = cls.env["sale.order"].create({
            "partner_id": cls.partner.id,
            "order_line": [Command.create({
                "product_id": cls.product.id, "product_uom_qty": 1, "price_unit": 100,
                "tax_id": [Command.clear()],
            })],
        })
        order.write({"state": "sale"})
        cls.line = order.order_line
        cls.line._ensure_value_costs()

    @mute_logger("odoo.sql_db")
    def test_stale_search_retries_specific_snapshot_conflict(self):
        snapshots = self.env["vinamilk.sale.cost"]
        # Reproduce the stale read of a transaction whose concurrent winner has
        # already inserted the row. Let the real SQL constraint reject creation.
        with patch.object(type(snapshots), "search", return_value=snapshots.browse()):
            with self.assertRaises(errors.SerializationFailure) as caught:
                self.line._ensure_value_costs()
        self.assertEqual(caught.exception.pgcode, errorcodes.SERIALIZATION_FAILURE)
        self.assertEqual(snapshots.search_count([("line_id", "=", self.line.id)]), 1)

    def test_other_unique_conflicts_are_preserved(self):
        snapshots = self.env["vinamilk.sale.cost"]
        conflict = errors.UniqueViolation("Unrelated uniqueness conflict")
        with patch.object(type(snapshots), "search", return_value=snapshots.browse()):
            with patch.object(type(snapshots), "create", side_effect=conflict):
                with self.assertRaises(errors.UniqueViolation) as caught:
                    self.line._ensure_value_costs()
        self.assertIs(caught.exception, conflict)
