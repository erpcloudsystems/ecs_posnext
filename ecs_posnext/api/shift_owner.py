"""Whose shift it is: nobody counts their own drawer unless POS Feature Access says so."""

import frappe
from frappe import _


def is_call_center_shift(cashier_shift):
	return "call center" in (frappe.db.get_value("POS Cashier Shift", cashier_shift, "pos_profile") or "").lower()


def assert_not_own_shift(cashier_shift):
	from ecs_posnext.api.feature_access import has_feature_access

	if is_call_center_shift(cashier_shift):
		return
	owner = frappe.db.get_value("POS Cashier Shift", cashier_shift, "cashier_user")
	if owner == frappe.session.user and not has_feature_access("close_own_shift"):
		frappe.throw(
			_("You cannot close your own shift. Another manager or the accountant has to count it."),
			title=_("Own Shift"),
		)
