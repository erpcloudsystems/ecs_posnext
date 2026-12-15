import frappe


def check_app_permission():
	"""Show the app on the desk home screen to the users who can open the POSNext workspace."""
	return frappe.session.user == "Administrator" or "Sales User" in frappe.get_roles()
