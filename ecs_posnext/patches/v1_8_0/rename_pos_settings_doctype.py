"""Rename ecs_posnext's own "POS Settings" DocType to "POS Next Settings".

The app used to ship a DocType named "POS Settings", which overwrote ERPNext's
Single "POS Settings" (ERPNext v16 patches then fail on it). Runs before model
sync so the following sync recreates ERPNext's Single and the app's renamed
DocType, keeping the existing rows. A no-op when the clash is not there.
"""

import frappe

OLD = "POS Settings"
NEW = "POS Next Settings"


def execute():
	if frappe.db.get_value("DocType", OLD, "module") != "POS Next":
		return  # no clash (ERPNext's own, or absent)

	if not frappe.db.exists("DocType", NEW):
		_rename_doctype()
		return

	# A model sync already created "POS Next Settings" next to the old record:
	# move the rows over (if the new table is still empty) and drop the clash.
	if frappe.db.table_exists(OLD) and not frappe.db.count(NEW):
		_copy_rows(OLD, NEW)
	for child in frappe.get_all("DocField", filters={"options": OLD, "fieldtype": "Table"}, pluck="parent"):
		frappe.db.set_value("DocField", {"parent": child, "options": OLD}, "options", NEW)
		if frappe.db.table_exists(child):
			frappe.db.sql(f"update `tab{child}` set parenttype=%s where parenttype=%s", (NEW, OLD))  # nosec
	frappe.db.sql("update `tabDocField` set options=%s where options=%s and fieldtype='Link'", (NEW, OLD))
	frappe.delete_doc("DocType", OLD, force=True, ignore_permissions=True, delete_permanently=True)
	frappe.db.commit()


def _rename_doctype():
	# DocType.before_rename wants Administrator and developer_mode for standard DocTypes
	user, dev_mode = frappe.session.user, frappe.conf.get("developer_mode")
	frappe.set_user("Administrator")
	frappe.conf.developer_mode = 1
	try:
		frappe.rename_doc("DocType", OLD, NEW, force=True)
	finally:
		frappe.conf.developer_mode = dev_mode
		frappe.set_user(user)
	frappe.db.commit()


def _copy_rows(old, new):
	old_cols = set(frappe.db.get_table_columns(old))
	cols = [c for c in frappe.db.get_table_columns(new) if c in old_cols]
	col_sql = ", ".join(f"`{c}`" for c in cols)
	frappe.db.sql(f"insert into `tab{new}` ({col_sql}) select {col_sql} from `tab{old}`")  # nosec
