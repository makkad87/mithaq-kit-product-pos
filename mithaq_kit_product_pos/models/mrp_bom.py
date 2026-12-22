from odoo import fields, models


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    is_kit_product_bom = fields.Boolean(
        string="Managed by Kit Product", readonly=True, copy=False,
        help="This kit BoM is kept in sync with the components entered on its Kit Product.")
