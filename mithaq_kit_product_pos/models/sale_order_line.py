from odoo import models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _get_kit_components_text(self):
        """Components to print under the line, or '' when the product is not a kit
        product or its components are set to stay hidden."""
        self.ensure_one()
        return self.product_id.product_tmpl_id._get_kit_components_print_text()
