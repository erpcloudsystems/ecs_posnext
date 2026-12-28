import frappe


def execute():
	"""A manager password now belongs to a user. Records named after the user are linked, and those of
	users who left are disabled. The others stay as they are, without a working password, until
	somebody chooses their user."""
	frappe.reload_doc("pos_next", "doctype", "pos_manager")
	taken = set(frappe.get_all("POS Manager", filters={"user": ["is", "set"]}, pluck="user"))
	for manager in frappe.get_all("POS Manager", fields=["name", "manager_name", "user", "enabled"]):
		if manager.user:
			continue
		user = frappe.db.get_value("User", manager.manager_name or manager.name, ["name", "full_name", "enabled"], as_dict=True)
		if not user or user.name in taken:
			frappe.get_doc("POS Manager", manager.name).add_comment(
				"Info", "Choose the user of this manager. Until then the password does not work."
			)
			continue
		taken.add(user.name)
		values = {
			"user": user.name,
			"full_name": user.full_name,
			"employee": frappe.db.get_value("Employee", {"user_id": user.name}, "name"),
		}
		if not user.enabled:
			values["enabled"] = 0
		frappe.db.set_value("POS Manager", manager.name, values)
