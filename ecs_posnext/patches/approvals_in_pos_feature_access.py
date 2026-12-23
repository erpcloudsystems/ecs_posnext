import frappe

from ecs_posnext.api.feature_access import DEFAULT_FEATURES

NEW_FEATURES = (
    "call_center_return_approval",
    "branch_return_approval",
    "coupon_approval",
    "customer_status_approval",
)


def execute():
    """The roles of these approvals were written in the code. Give each its record with the same
    roles, unless roles were already chosen for it."""
    for key in NEW_FEATURES:
        if frappe.db.exists("POS Feature Access", key):
            doc = frappe.get_doc("POS Feature Access", key)
        else:
            doc = frappe.get_doc({"doctype": "POS Feature Access", "feature_key": key})
        if not doc.roles:
            for role in DEFAULT_FEATURES[key]["roles"]:
                if frappe.db.exists("Role", role):
                    doc.append("roles", {"role": role})
        doc.save(ignore_permissions=True)
