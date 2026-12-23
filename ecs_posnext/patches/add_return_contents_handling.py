import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Returns: where each content of a meal went, and which items go back to stock by default."""
    create_custom_fields(
        {
            "Item": [
                {
                    "fieldname": "custom_back_to_stock_on_return",
                    "label": "Back to Stock on Return",
                    "fieldtype": "Check",
                    "insert_after": "is_stock_item",
                    "default": "0",
                    "description": "The POS return screen starts this item, alone or inside a meal, on Back to Stock "
                    "instead of Wastage (a closed drink, a sauce packet). The user can still change it.",
                }
            ],
            "Sales Invoice Item": [
                {
                    "fieldname": "custom_contents_handling",
                    "label": "Contents Handling",
                    "fieldtype": "Small Text",
                    "insert_after": "custom_return_handling",
                    "read_only": 1,
                    "hidden": 1,
                    "no_copy": 1,
                    "print_hide": 1,
                }
            ],
        },
        ignore_validate=True,
    )
    frappe.clear_cache(doctype="Item")
    frappe.clear_cache(doctype="Sales Invoice Item")
