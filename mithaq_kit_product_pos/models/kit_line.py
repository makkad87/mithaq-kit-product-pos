from odoo import api, fields, models


class MithaqKitLine(models.Model):
    _name = 'mithaq.kit.line'
    _description = "Kit Product Component"
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    product_tmpl_id = fields.Many2one(
        'product.template', string="Kit Product", required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='product_tmpl_id.company_id')
    product_id = fields.Many2one(
        'product.product', string="Component", required=True, ondelete='restrict',
        check_company=True,
        domain="[('type', '=', 'consu'), ('is_kit_product', '=', False)]")
    product_qty = fields.Float(string="Quantity", digits='Product Unit', default=1.0, required=True)
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uom_ids')
    product_uom_id = fields.Many2one(
        'uom.uom', string="Unit", required=True, ondelete='restrict',
        compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', allowed_uom_ids)]")
    currency_id = fields.Many2one(related='product_tmpl_id.currency_id')
    lst_price = fields.Float(
        string="Unit Price", compute='_compute_prices', min_display_digits='Product Price',
        help="Sales price of one unit of the component, in the line's unit.")
    subtotal = fields.Monetary(
        string="Value", compute='_compute_prices', currency_field='currency_id',
        help="Quantity × unit sales price: what the components would cost if sold one by one.")

    _qty_positive = models.Constraint(
        'CHECK(product_qty > 0)',
        "The quantity of a kit component must be greater than zero.",
    )

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        for line in self:
            line.allowed_uom_ids = line.product_id.uom_id | line.product_id.uom_ids

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        for line in self:
            if line.product_id and line.product_uom_id not in line.product_id.uom_id | line.product_id.uom_ids:
                line.product_uom_id = line.product_id.uom_id

    @api.depends('product_id', 'product_qty', 'product_uom_id')
    def _compute_prices(self):
        for line in self:
            product = line.product_id
            if not product:
                line.lst_price = line.subtotal = 0.0
                continue
            uom = line.product_uom_id or product.uom_id
            line.lst_price = product.uom_id._compute_price(product.lst_price, uom)
            line.subtotal = line.lst_price * line.product_qty

    def _get_cost(self):
        """Cost of the line's quantity, in the company currency."""
        self.ensure_one()
        uom = self.product_uom_id or self.product_id.uom_id
        return self.product_id.uom_id._compute_price(self.product_id.standard_price, uom) * self.product_qty

    def _get_display_line(self):
        self.ensure_one()
        qty = ('%f' % self.product_qty).rstrip('0').rstrip('.')
        return f"{qty} {self.product_uom_id.name} × {self.product_id.display_name}"

    # Edits made to lines directly (not through the kit product form) keep the BoM in sync too.
    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self.env.context.get('kit_skip_bom_sync'):
            lines.product_tmpl_id._sync_kit_bom()
        return lines

    def write(self, vals):
        templates = self.product_tmpl_id
        res = super().write(vals)
        if not self.env.context.get('kit_skip_bom_sync'):
            (templates | self.product_tmpl_id)._sync_kit_bom()
        return res

    def unlink(self):
        templates = self.product_tmpl_id
        res = super().unlink()
        if not self.env.context.get('kit_skip_bom_sync'):
            templates.exists()._sync_kit_bom()
        return res
