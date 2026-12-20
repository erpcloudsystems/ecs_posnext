import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """What was chosen for each returned item: stock, wastage or loaded (charged to an employee)."""
    create_custom_fields({
        "Sales Invoice Item": [{
            "fieldname": "custom_return_handling",
            "label": "Return Handling",
            "fieldtype": "Select",
            "options": "\nstock\nwastage\nloaded",
            "read_only": 1,
            "no_copy": 1,
            "insert_after": "item_name",
        }]
    }, update=True)
