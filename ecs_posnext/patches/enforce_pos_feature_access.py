import frappe

from ecs_posnext.api.feature_access import DEFAULT_FEATURES

NEW_FEATURES = ("item_manager", "product_editor", "cash_difference_approval")

SETTINGS = {
    "POS Return Settings": {
        "require_manager_password": 1,
        "manager_approval_minutes": 15,
        "password_attempts": 5,
        "password_lock_minutes": 10,
    },
    "All Orders Settings": {
        "delete_draft_carts_after_hours": 1,
        "delete_waiting_orders_after_hours": 0,
    },
}


def execute():
    """The server now checks these features: give each its default roles, unless roles were
    already chosen. A single DocType does not take the defaults of new fields by itself."""
    for key in NEW_FEATURES:
        data = DEFAULT_FEATURES[key]
        if frappe.db.exists("POS Feature Access", key):
            doc = frappe.get_doc("POS Feature Access", key)
        else:
            doc = frappe.get_doc({"doctype": "POS Feature Access", "feature_key": key})
        if not doc.roles:
            for role in data["roles"]:
                if frappe.db.exists("Role", role):
                    doc.append("roles", {"role": role})
        doc.save(ignore_permissions=True)

    for doctype, values in SETTINGS.items():
        saved = set(
            row[0] for row in frappe.db.sql("SELECT `field` FROM `tabSingles` WHERE `doctype` = %s", doctype)
        )
        for fieldname, value in values.items():
            if fieldname not in saved:
                frappe.db.set_single_value(doctype, fieldname, value)
