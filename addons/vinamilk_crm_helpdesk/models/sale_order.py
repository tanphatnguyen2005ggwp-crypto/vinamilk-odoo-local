from odoo import api, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.constrains("partner_id", "company_id", "team_id", "ticket_ids")
    def _check_vinamilk_ticket_links(self):
        self.ticket_ids._check_vinamilk_order_links()
