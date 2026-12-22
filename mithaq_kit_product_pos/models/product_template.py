from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError

KIT_SYNC_FIELDS = {'is_kit_product', 'kit_line_ids', 'uom_id', 'company_id'}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_kit_product = fields.Boolean(
        string="Kit Product",
        help="Sell this product at its own fixed price, as a set of other products (e.g. a "
             "box of assorted chocolates). Selling it takes its components out of stock.")
    kit_line_ids = fields.One2many(
        'mithaq.kit.line', 'product_tmpl_id', string="Kit Components", copy=True)
    kit_show_components = fields.Boolean(
        string="Show Components", default=True,
        help="List the components under this product on the POS receipt, quotations, "
             "sales orders and invoices.")
    kit_components_value = fields.Monetary(
        string="Components Value", compute='_compute_kit_components', currency_field='currency_id',
        help="What the components would cost if sold one by one, at their sales prices.")
    kit_components_text = fields.Text(
        string="Components Summary", compute='_compute_kit_components')

    @api.depends('kit_line_ids.subtotal', 'kit_line_ids.product_qty',
                 'kit_line_ids.product_uom_id', 'kit_line_ids.product_id')
    @api.depends_context('lang')
    def _compute_kit_components(self):
        for tmpl in self:
            lines = tmpl.kit_line_ids.filtered('product_id')
            tmpl.kit_components_value = sum(lines.mapped('subtotal'))
            tmpl.kit_components_text = '\n'.join(line._get_display_line() for line in lines) or False

    @api.constrains('is_kit_product', 'kit_line_ids')
    def _check_kit_components(self):
        for tmpl in self:
            if not tmpl.is_kit_product:
                continue
            if not tmpl.kit_line_ids:
                raise ValidationError(self.env._(
                    "The kit product %(name)s needs at least one component.", name=tmpl.display_name))
            if tmpl.kit_line_ids.product_id.product_tmpl_id & tmpl:
                raise ValidationError(self.env._(
                    "The kit product %(name)s cannot be one of its own components.",
                    name=tmpl.display_name))

    @api.onchange('is_kit_product')
    def _onchange_is_kit_product(self):
        if self.is_kit_product:
            self.type = 'consu'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_kit_product'):
                vals['type'] = 'consu'
        templates = super(ProductTemplate, self.with_context(kit_skip_bom_sync=True)).create(vals_list)
        templates = templates.with_env(self.env)
        templates.filtered('is_kit_product')._sync_kit_bom()
        return templates

    def write(self, vals):
        if vals.get('is_kit_product'):
            vals = dict(vals, type='consu')
        res = super(ProductTemplate, self.with_context(kit_skip_bom_sync=True)).write(vals)
        if KIT_SYNC_FIELDS & vals.keys():
            self._sync_kit_bom()
        return res

    def _get_kit_bom(self):
        self.ensure_one()
        return self.env['mrp.bom'].sudo().with_context(active_test=False).search([
            ('product_tmpl_id', '=', self.id),
            ('is_kit_product_bom', '=', True),
        ], order='active desc, id desc', limit=1)

    def _sync_kit_bom(self):
        """Mirror the kit components into one phantom BoM, so that sale_mrp and pos_mrp take
        the components out of stock (and value the cost) whenever the kit is sold.

        Runs as superuser: salespeople and cashiers build kits without manufacturing rights.
        """
        MrpBom = self.env['mrp.bom'].sudo()
        for tmpl in self.exists():
            bom = tmpl._get_kit_bom()
            if not tmpl.is_kit_product:
                if bom.active:
                    bom.active = False
                continue
            line_commands = []
            existing = {line.product_id: line for line in bom.bom_line_ids}
            for kit_line in tmpl.kit_line_ids:
                line_vals = {
                    'product_id': kit_line.product_id.id,
                    'product_qty': kit_line.product_qty,
                    'product_uom_id': kit_line.product_uom_id.id,
                    'sequence': kit_line.sequence,
                }
                bom_line = existing.pop(kit_line.product_id, None)
                # Update lines in place: stock moves of sold kits point to them.
                line_commands.append(Command.update(bom_line.id, line_vals) if bom_line
                                     else Command.create(line_vals))
            line_commands += [Command.delete(line.id) for line in existing.values()]
            bom_vals = {
                'type': 'phantom',
                'product_qty': 1.0,
                'product_uom_id': tmpl.uom_id.id,
                'company_id': tmpl.company_id.id,
                'bom_line_ids': line_commands,
            }
            if bom:
                if not bom.active:
                    bom_vals['active'] = True
                bom.write(bom_vals)
            else:
                MrpBom.create(dict(bom_vals, product_tmpl_id=tmpl.id, is_kit_product_bom=True))
            cost = sum(line._get_cost() for line in tmpl.kit_line_ids)
            variants = tmpl.product_variant_ids.sudo().filtered(
                lambda p: tmpl.currency_id.compare_amounts(p.standard_price, cost) != 0)
            if variants:
                variants.standard_price = cost

    def _get_kit_components_print_text(self):
        self.ensure_one()
        if self.is_kit_product and self.kit_show_components:
            return self.kit_components_text or ''
        return ''

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + [
            'is_kit_product', 'kit_show_components', 'kit_components_text']
