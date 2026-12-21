import frappe

from ecs_posnext.api.feature_access import DEFAULT_FEATURES


def execute():
    """Create a POS Feature Access record for each default feature that has none yet."""
    for key, data in DEFAULT_FEATURES.items():
        if frappe.db.exists("POS Feature Access", key):
            continue
        roles = [r for r in data["roles"] if frappe.db.exists("Role", r)]
        frappe.get_doc(
            {
                "doctype": "POS Feature Access",
                "feature_key": key,
                "title": data["title"],
                "description": data["description"],
                "roles": [{"role": r} for r in roles],
            }
        ).insert(ignore_permissions=True)
