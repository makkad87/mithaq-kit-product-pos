from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.point_of_sale.tests.common import CommonPosTest


class KitProductMixin:

    @classmethod
    def _create_kit_setup(cls):
        Template = cls.env['product.template']
        cls.dark, cls.milk, cls.praline = (Template.create({
            'name': name,
            'type': 'consu',
            'is_storable': True,
            'list_price': price,
            'standard_price': cost,
            'available_in_pos': True,
            'taxes_id': [Command.clear()],
        }).product_variant_id for name, price, cost in [
            ('Dark Truffle', 100.0, 40.0),
            ('Milk Hazelnut', 80.0, 30.0),
            ('Praline Box', 500.0, 200.0),
        ])
        cls.kit = Template.create({
            'name': 'Chocolate Box 10,000',
            'is_kit_product': True,
            'list_price': 10000.0,
            'available_in_pos': True,
            'taxes_id': [Command.clear()],
            'kit_line_ids': [
                Command.create({'product_id': cls.dark.id, 'product_qty': 30}),
                Command.create({'product_id': cls.milk.id, 'product_qty': 25}),
                Command.create({'product_id': cls.praline.id, 'product_qty': 4}),
            ],
        })
        cls.kit_product = cls.kit.product_variant_id

    def _set_stock(self, location, qty=100.0):
        for product in (self.dark, self.milk, self.praline):
            self.env['stock.quant']._update_available_quantity(product, location, qty)

    def _assert_components_left(self, qty_before=100.0, kits=1):
        self.assertEqual(self.dark.qty_available, qty_before - 30 * kits)
        self.assertEqual(self.milk.qty_available, qty_before - 25 * kits)
        self.assertEqual(self.praline.qty_available, qty_before - 4 * kits)


@tagged('post_install', '-at_install')
class TestKitProduct(KitProductMixin, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_kit_setup()
        cls.partner = cls.env['res.partner'].create({'name': 'Kit Customer'})
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)

    def test_kit_bom_created(self):
        self.assertEqual(self.kit.type, 'consu')
        bom = self.kit._get_kit_bom()
        self.assertTrue(bom.active)
        self.assertEqual(bom.type, 'phantom')
        self.assertTrue(bom.is_kit_product_bom)
        self.assertEqual(
            {(line.product_id, line.product_qty) for line in bom.bom_line_ids},
            {(self.dark, 30), (self.milk, 25), (self.praline, 4)})
        self.assertTrue(self.kit.is_kits)
        self.assertEqual(self.kit.kit_components_value, 30 * 100 + 25 * 80 + 4 * 500)
        self.assertEqual(self.kit_product.standard_price, 30 * 40 + 25 * 30 + 4 * 200)

    def test_kit_bom_follows_component_edits(self):
        bom = self.kit._get_kit_bom()
        dark_bom_line = bom.bom_line_ids.filtered(lambda l: l.product_id == self.dark)
        dark_line = self.kit.kit_line_ids.filtered(lambda l: l.product_id == self.dark)
        milk_line = self.kit.kit_line_ids.filtered(lambda l: l.product_id == self.milk)
        self.kit.write({'kit_line_ids': [
            Command.update(dark_line.id, {'product_qty': 12}),
            Command.delete(milk_line.id),
        ]})
        self.assertEqual(self.kit._get_kit_bom(), bom)
        self.assertEqual(
            {(line.product_id, line.product_qty) for line in bom.bom_line_ids},
            {(self.dark, 12), (self.praline, 4)})
        # The dark line is updated in place: moves of sold kits keep pointing at it
        self.assertTrue(dark_bom_line.exists())
        # Direct edits of the components keep the BoM in sync as well
        dark_line.product_qty = 6
        self.assertEqual(dark_bom_line.product_qty, 6)

    def test_untick_kit_archives_bom(self):
        bom = self.kit._get_kit_bom()
        self.kit.is_kit_product = False
        self.assertFalse(bom.active)
        self.assertFalse(self.kit.is_kits)
        self.kit.is_kit_product = True
        self.assertTrue(bom.active)
        self.assertEqual(self.kit._get_kit_bom(), bom)

    def test_constraints(self):
        with self.assertRaises(ValidationError):
            self.env['product.template'].create({'name': 'Empty Kit', 'is_kit_product': True})
        with self.assertRaises(ValidationError):
            self.kit.write({'kit_line_ids': [
                Command.create({'product_id': self.kit_product.id, 'product_qty': 1})]})

    def test_kit_form(self):
        """The backend form builds a kit product the way a salesperson does."""
        form = Form(self.env['product.template'].with_context(default_is_kit_product=True))
        form.name = 'Small Kit'
        form.list_price = 500.0
        with form.kit_line_ids.new() as line:
            line.product_id = self.dark
            line.product_qty = 3
        kit = form.save()
        self.assertEqual(kit.kit_components_value, 300.0)
        self.assertEqual(kit._get_kit_bom().bom_line_ids.product_id, self.dark)

    def test_pos_create_product_dialog(self):
        """The POS hamburger menu › Create Product dialog can build a kit product."""
        action = self.env.ref('point_of_sale.product_template_action_add_pos')
        view = self.env.ref('point_of_sale.product_template_view_form_normalized_pos')
        context = safe_eval(action.context)
        self.assertEqual(action.view_id, view)
        form = Form(self.env['product.template'].with_context(**context), view=view)
        form.name = 'POS Kit'
        form.is_kit_product = True
        form.list_price = 1000.0
        with form.kit_line_ids.new() as line:
            line.product_id = self.milk
            line.product_qty = 5
        kit = form.save()
        self.assertTrue(kit.is_kit_product)
        self.assertEqual(kit._get_kit_bom().bom_line_ids.product_id, self.milk)
        fields = self.env['product.template']._load_pos_data_fields(False)
        self.assertTrue({'is_kit_product', 'kit_show_components', 'kit_components_text'} <= set(fields))

    def test_pos_dialog_requires_category_when_pos_limits_them(self):
        """A POS that limits its categories never shows uncategorized products, so the
        Create Product dialog requires a POS category there (and only there)."""
        view = self.env.ref('point_of_sale.product_template_view_form_normalized_pos')
        category = self.env['pos.category'].create({'name': 'Kits'})

        Template = self.env['product.template']
        # (the test Form only enforces `required` on False values, not on empty many2many)
        form = Form(Template.with_context(pos_limit_categories=True), view=view)
        self.assertTrue(form._get_modifier('pos_categ_ids', 'required'))
        form.name = 'Category Kit'
        form.is_kit_product = True
        form.pos_categ_ids.add(category)
        with form.kit_line_ids.new() as line:
            line.product_id = self.dark
        self.assertEqual(form.save().pos_categ_ids, category)

        form = Form(Template, view=view)
        self.assertFalse(form._get_modifier('pos_categ_ids', 'required'))

    def test_components_text_for_documents(self):
        text = self.kit.kit_components_text
        self.assertIn('30 Units × Dark Truffle', text)
        self.assertEqual(len(text.splitlines()), 3)
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.kit_product.id})],
        })
        self.assertEqual(order.order_line._get_kit_components_text(), text)
        self.kit.kit_show_components = False
        self.assertEqual(order.order_line._get_kit_components_text(), '')

    def test_sale_order_takes_components_out_of_stock(self):
        self._set_stock(self.warehouse.lot_stock_id)
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'warehouse_id': self.warehouse.id,
            'order_line': [Command.create({'product_id': self.kit_product.id, 'product_uom_qty': 2})],
        })
        self.assertEqual(order.order_line.price_unit, 10000.0)
        self.assertEqual(order.amount_untaxed, 20000.0)
        order.action_confirm()
        picking = order.picking_ids
        self.assertEqual(picking.move_ids.product_id, self.dark | self.milk | self.praline)
        picking.action_assign()
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self._assert_components_left(kits=2)
        self.assertEqual(order.order_line.qty_delivered, 2)
        # Invoice prints the components too
        invoice = order._create_invoices()
        self.assertEqual(invoice.invoice_line_ids._get_kit_components_text(),
                         self.kit.kit_components_text)


@tagged('post_install', '-at_install')
class TestKitProductPos(KitProductMixin, CommonPosTest):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_kit_setup()

    def test_pos_order_takes_components_out_of_stock(self):
        location = self.pos_config_usd.picking_type_id.default_location_src_id
        self._set_stock(location)
        order, _refund = self.create_backend_pos_order({
            'line_data': [{'product_id': self.kit_product.id, 'qty': 1}],
            'payment_data': [{'payment_method_id': self.cash_payment_method.id}],
        })
        self.assertEqual(order.amount_total, 10000.0)
        self.assertEqual(order.state, 'paid')
        self.pos_config_usd.current_session_id.action_pos_session_closing_control()
        moves = order.picking_ids.move_ids
        self.assertEqual(moves.product_id, self.dark | self.milk | self.praline)
        self.assertTrue(all(m.state == 'done' for m in moves))
        self._assert_components_left()
        self.assertEqual(order.lines.total_cost, 30 * 40 + 25 * 30 + 4 * 200)
