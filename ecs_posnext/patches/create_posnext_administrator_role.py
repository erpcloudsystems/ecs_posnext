import frappe

ROLE = "POSNext Administrator"


def execute():
    """Role that manages POS Next settings (POS Feature Access). Runs before the DocType sync
    because the DocType permissions point at this role."""
    if frappe.db.exists("Role", ROLE):
        return
    frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)
