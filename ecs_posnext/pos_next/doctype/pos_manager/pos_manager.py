# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt

import secrets

import frappe
from frappe import _
from frappe.model.document import Document

from ecs_posnext.api.manager_approval import password_of


class POSManager(Document):
	def before_insert(self):
		self.manager_name = self.user

	def validate(self):
		self.validate_user()
		self.full_name = frappe.db.get_value("User", self.user, "full_name")
		self.employee = frappe.db.get_value("Employee", {"user_id": self.user}, "name")
		self.validate_password()

	def validate_user(self):
		filters = {"user": self.user}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		other = frappe.db.get_value("POS Manager", filters, "name")
		if other:
			frappe.throw(_("User {0} already has a manager password: {1}.").format(self.user, other))
		if self.enabled and not frappe.db.get_value("User", self.user, "enabled"):
			frappe.throw(_("User {0} is disabled, so this manager cannot be enabled.").format(self.user))

	def validate_password(self):
		"""The screens ask for the password alone, so it has to point to one person."""
		if not self.enabled:
			return
		password = self.password
		if not password or self.is_dummy_password(password):
			password = password_of(self.name)
		if not password:
			return
		for name in frappe.get_all(
			"POS Manager", filters={"enabled": 1, "name": ["!=", self.name or ""]}, pluck="name"
		):
			if password_of(name) == password.strip():
				frappe.throw(_("Another manager uses this password. Choose a different one."))


# 0000, 1111... and runs such as 1234 or 9876 are the first ones anybody tries
_EASY = {str(d) * 4 for d in range(10)} | {
	run[i : i + 4] for run in ("0123456789", "9876543210") for i in range(7)
}


@frappe.whitelist()
def generate_password():
	"""Four digits that no manager has, enabled or not."""
	frappe.has_permission("POS Manager", "write", throw=True)
	taken = {
		password_of(name)
		for name in frappe.get_all("POS Manager", pluck="name")
	}
	free = [code for code in (f"{n:04d}" for n in range(10000)) if code not in taken and code not in _EASY]
	return secrets.choice(free)


@frappe.whitelist(methods=["POST"])
def show_password(name):
	"""The saved password, for a System Manager. It approves in the manager's name, so the record
	keeps who saw it."""
	frappe.only_for("System Manager")
	password = password_of(name)
	if not password:
		frappe.throw(_("This password cannot be read. Generate a new one."))
	frappe.get_doc("POS Manager", name).add_comment("Info", _("saw the password"))
	return password
