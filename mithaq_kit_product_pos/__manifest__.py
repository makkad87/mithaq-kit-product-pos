{
    'name': 'Kit Products in POS',
    'version': '19.0.1.0.3',
    'summary': 'Sell sets of products at one fixed price in POS and Sales, '
               'taking their components out of stock',
    'description': """
Kit Products in POS
===================
Sell a set of products at one fixed price, e.g. a box of assorted chocolates for 10,000.
The salesperson builds the kit on the spot; when it is sold, its components leave the
stock. The kit itself holds none.

* Tick **Kit Product** on a product and list its components with quantities and units
* The sales price is the kit's fixed price; the components' value is shown next to it
* Build kits from the Point of Sale too: menu > Create Product
* Selling a kit in the Point of Sale or on a sales order takes its components out of stock
* A kit bill of materials is created and kept in sync automatically
* The kit's cost is set from the cost of its components
* Choose per product whether the components are listed on POS receipts, quotations,
  sales orders and invoices
* When a Point of Sale is restricted to some categories, new products created there get
  one of them, so they show up right away
* Kit Products menus in Sales and Point of Sale
* Arabic translation included
""",
    'author': 'Mithaq',
    'support': 'support@mithaqtech.com',
    'category': 'Sales/Point of Sale',
    'license': 'LGPL-3',
    'depends': ['sale_management', 'sale_mrp', 'pos_mrp'],
    'data': [
        'security/ir.model.access.csv',
        'views/product_views.xml',
        'report/report_templates.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'mithaq_kit_product_pos/static/src/**/*',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/pos_kit_screenshot.png',
        'static/description/product_form.png',
        'static/description/pos_receipt.png',
        'static/description/sales_order.png',
        'static/description/delivery.png',
    ],
    'installable': True,
    'application': False,
}
