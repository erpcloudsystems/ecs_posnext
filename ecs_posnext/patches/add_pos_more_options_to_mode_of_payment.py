import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELD = "custom_pos_more_options"


def execute():
    """Mode of Payment setting: keep a method that is rarely used under "More options" in the POS.

    Set once for Hospitality and Staff Meal. After that it belongs to whoever edits the Mode of
    Payment, so it is never changed again here.
    """
    if frappe.db.exists("Custom Field", f"Mode of Payment-{FIELD}"):
        return

    create_custom_fields(
        {
            "Mode of Payment": [
                {
                    "fieldname": FIELD,
                    "label": "Show Under More Options in POS",
                    "fieldtype": "Check",
                    "insert_after": "type",
                    "default": "0",
                    "description": "The Call Center payment screen keeps this method under More options.",
                }
            ]
        },
        ignore_validate=True,
    )

    for name in frappe.get_all("Mode of Payment", pluck="name"):
        if name.strip().lower().startswith(("hospitality", "staff meal")):
            frappe.db.set_value("Mode of Payment", name, FIELD, 1, update_modified=False)
