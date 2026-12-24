import frappe


def execute():
	"""A new setting of a single starts empty on a site that already saved it: turn it on."""
	frappe.reload_doc("pos_next", "doctype", "pos_return_settings")
	frappe.db.set_single_value("POS Return Settings", "write_off_packaging", 1)
