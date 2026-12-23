import frappe

from ecs_posnext.patches import refresh_posnext_navigation


def execute():
    """The Item Manager page is gone: Product Editor does its work. Roles that could open it keep
    the same rights through Product Editor."""
    if frappe.db.exists("POS Feature Access", "item_manager"):
        old = frappe.get_all(
            "Has Role", filters={"parent": "item_manager", "parenttype": "POS Feature Access"}, pluck="role"
        )
        if frappe.db.exists("POS Feature Access", "product_editor"):
            doc = frappe.get_doc("POS Feature Access", "product_editor")
            have = {row.role for row in doc.roles}
            for role in old:
                if role not in have:
                    doc.append("roles", {"role": role})
            doc.save(ignore_permissions=True)
        frappe.delete_doc("POS Feature Access", "item_manager", ignore_permissions=True, force=True)
    if frappe.db.exists("Page", "item_manager"):
        frappe.delete_doc("Page", "item_manager", ignore_permissions=True, force=True)
    refresh_posnext_navigation.execute()
