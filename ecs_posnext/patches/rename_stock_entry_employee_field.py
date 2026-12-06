# Copyright (c) 2026, ECS and contributors
"""Stock Entry: rename the employee field custom_empolyee → custom_employee.

Creates custom_employee with the same settings (unless it exists), copies the values across
where the new field is empty, and removes the misspelled field and its column. The kak app
no longer ships the old field in its fixtures, which re-created it on every migrate.
"""

import frappe

OLD, NEW = "custom_empolyee", "custom_employee"


def execute():
	old_name, new_name = f"Stock Entry-{OLD}", f"Stock Entry-{NEW}"
	if not frappe.db.exists("Custom Field", old_name):
		return

	if not frappe.db.exists("Custom Field", new_name):
		new = frappe.copy_doc(frappe.get_doc("Custom Field", old_name))
		new.fieldname = NEW
		new.name = new_name
		new.label = "Employee"
		new.insert(ignore_permissions=True)  # adds the column
	elif frappe.db.get_value("Custom Field", new_name, "label") == "Empolyee":
		frappe.db.set_value("Custom Field", new_name, "label", "Employee")

	if frappe.db.has_column("Stock Entry", OLD) and frappe.db.has_column("Stock Entry", NEW):
		frappe.db.sql(
			f"""UPDATE `tabStock Entry` SET `{NEW}` = `{OLD}`
			WHERE IFNULL(`{OLD}`, '') != '' AND IFNULL(`{NEW}`, '') = ''"""
		)

	# Anything placed after the old field now follows the new one
	for cf in frappe.get_all("Custom Field", filters={"dt": "Stock Entry", "insert_after": OLD}, pluck="name"):
		frappe.db.set_value("Custom Field", cf, "insert_after", NEW)
	frappe.delete_doc("Custom Field", old_name, ignore_permissions=True)
	if frappe.db.sql("SHOW COLUMNS FROM `tabStock Entry` LIKE %s", OLD):  # live check, not the cache
		frappe.db.sql_ddl(f"ALTER TABLE `tabStock Entry` DROP COLUMN `{OLD}`")
	frappe.clear_cache(doctype="Stock Entry")
	frappe.db.commit()
