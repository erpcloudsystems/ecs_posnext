import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELD = "custom_sell_to_default_customer_only"


def execute():
    """POS Profile setting: the cashier sells to the profile's customer and cannot pick another.

    Switched on once, for the profiles that already sell to a Walk In customer. After that the
    setting belongs to whoever edits the POS Profile, so it is never changed again here.
    """
    if frappe.db.exists("Custom Field", f"POS Profile-{FIELD}"):
        return

    create_custom_fields(
        {
            "POS Profile": [
                {
                    "fieldname": FIELD,
                    "label": "Sell to Default Customer Only",
                    "fieldtype": "Check",
                    "insert_after": "customer",
                    "default": "0",
                    "depends_on": "customer",
                    "description": "The POS uses the customer above for every new order and hides the customer search.",
                }
            ]
        },
        ignore_validate=True,
    )

    for profile in frappe.get_all(
        "POS Profile", filters={"customer": ["is", "set"]}, fields=["name", "customer"]
    ):
        customer_name = frappe.db.get_value("Customer", profile.customer, "customer_name") or ""
        if customer_name.strip().lower().startswith("walk in"):
            frappe.db.set_value("POS Profile", profile.name, FIELD, 1, update_modified=False)
