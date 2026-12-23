"""Which branch a user works in, for the screens that show one branch's orders."""

import frappe
from frappe import _

# These oversee every branch and usually have no shift of their own.
ALL_BRANCH_ROLES = {"System Manager", "Call center manager", "Deputy Call Center Manager"}


def own_branches(user=None):
	"""The branches a user works in, or None for a user who covers all of them.

	The open shift decides. Without one it is the POS Profiles the user is assigned to, so a
	kitchen screen keeps working between two shifts."""
	user = user or frappe.session.user
	if user == "Administrator" or ALL_BRANCH_ROLES & set(frappe.get_roles(user)):
		return None

	profile = frappe.db.get_value(
		"POS Opening Shift",
		{"user": user, "status": "Open", "docstatus": 1},
		"pos_profile",
		order_by="creation desc",
	)
	profiles = [profile] if profile else frappe.get_all(
		"POS Profile User", filters={"user": user, "parenttype": "POS Profile"}, pluck="parent"
	)
	branches = set()
	for name in profiles:
		branch = frappe.db.get_value("POS Profile", name, "branch")
		if not branch or "call center" in name.lower():
			return None
		branches.add(branch)
	return branches


def assert_own_branch(order_branch, number=None):
	"""Refuse to act on an order of another branch. A user tied to no branch is not limited here."""
	own = own_branches()
	if own and order_branch and order_branch not in own:
		frappe.throw(
			_("Order {0} belongs to {1}. Only that branch can do this.").format(number or "", order_branch),
			frappe.PermissionError,
		)


def kitchen_branches(user=None):
	"""The branches whose kitchen screens a user may open, or None for all of them.

	KDS Settings decides per branch: the branch's own users and the ones listed in Screen Users,
	or everyone when the limit is switched off there."""
	user = user or frappe.session.user
	own = own_branches(user)
	if own is None:
		return None
	settings = frappe.get_all("KDS Settings", fields=["name", "branch", "limit_to_branch_users"])
	listed = set(
		frappe.get_all(
			"KDS Screen User", filters={"user": user, "parenttype": "KDS Settings"}, pluck="parent"
		)
	)
	allowed = set(own)
	for row in settings:
		if row.name in listed or not row.limit_to_branch_users:
			allowed.add(row.branch)
	if not settings and not allowed:
		return None  # kitchen settings were never set up on this site
	return allowed


def assert_kitchen_branch(branch):
	allowed = kitchen_branches()
	if allowed is not None and branch and branch not in allowed:
		frappe.throw(
			_("This user cannot open the kitchen of {0}. Add the user in KDS Settings, Screen Users.").format(branch),
			frappe.PermissionError,
		)


def kitchen_branch_filter(branch=None):
	"""Value for a `branch` filter: the asked branch once checked, else every allowed one.
	None means no filter."""
	if branch:
		assert_kitchen_branch(branch)
		return branch
	allowed = kitchen_branches()
	return None if allowed is None else ["in", sorted(allowed) or [""]]
