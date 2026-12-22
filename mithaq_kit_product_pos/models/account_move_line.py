from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _get_kit_components_text(self):
        """Components to print under the invoice line ('' when not applicable)."""
        self.ensure_one()
        return self.product_id.product_tmpl_id._get_kit_components_print_text()
