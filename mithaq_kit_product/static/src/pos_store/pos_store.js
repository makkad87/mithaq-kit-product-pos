import { PosStore } from "@point_of_sale/app/services/pos_store";
import { patch } from "@web/core/utils/patch";

patch(PosStore.prototype, {
    /**
     * When the POS only shows some categories, a product created from the hamburger
     * menu › Create Product without one of them is neither loaded nor found by search.
     * Pre-fill the POS Category (selected category, else the first allowed one) and
     * make it required in the dialog, so a new kit product is visible right away.
     */
    getNewProductCategoryContext() {
        const { limit_categories, iface_available_categ_ids } = this.config;
        if (!limit_categories || !iface_available_categ_ids?.length) {
            return {};
        }
        const allowed = iface_available_categ_ids;
        const selected = allowed.find((categ) => categ.id === this.selectedCategory?.id);
        const category = selected || allowed[0];
        return {
            pos_limit_categories: true,
            default_pos_categ_ids: [[6, 0, [category.id]]],
        };
    },

    async editProduct(product) {
        const categoryContext = product ? {} : this.getNewProductCategoryContext();
        if (!Object.keys(categoryContext).length) {
            return super.editProduct(...arguments);
        }
        // Same flow as point_of_sale's editProduct for a new product, plus the category context.
        this.action.doAction("point_of_sale.product_template_action_add_pos", {
            props: {
                onSave: async (record) => {
                    await this.data.read("product.template", [record.evalContext.id]);
                    await this.data.searchRead("product.product", [
                        ["product_tmpl_id", "=", record.evalContext.id],
                    ]);
                    if (this.selectedCategory?.id && !this.productsToDisplay.length) {
                        this.setSelectedCategory(0);
                    }
                    this.action.doAction({ type: "ir.actions.act_window_close" });
                },
            },
            additionalContext: {
                taxes_readonly: false,
                ...categoryContext,
            },
        });
    },
});
