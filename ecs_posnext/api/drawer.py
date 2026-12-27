"""Cash a manager takes out of an open shift's drawer.

The document that moves the cash belongs to another app, which offers it through two hooks:
  pos_shift_cash_out(opening_shift)  -> rows {amount, reference_doctype, reference_name, sent_to,
                                        taken_by, taken_on, remarks}
  pos_drawer_withdraw(opening_shift, amount, sent_to, manager, remarks) -> document name
Without them nothing is taken from a drawer and the button does not show.
"""

import frappe
from frappe import _
from frappe.utils import flt


def cash_taken_out(opening_shift):
	rows = []
	for method in frappe.get_hooks("pos_shift_cash_out"):
		rows += frappe.get_attr(method)(opening_shift) or []
	return rows


def can_withdraw():
	return bool(frappe.get_hooks("pos_drawer_withdraw"))


def _own_open_shift():
	shift = frappe.db.get_value(
		"POS Opening Shift",
		{"user": frappe.session.user, "status": "Open", "docstatus": 1, "pos_closing_shift": ["is", "not set"]},
		["name", "pos_profile"],
		order_by="creation desc",
		as_dict=True,
	)
	if not shift:
		frappe.throw(_("You have no open shift."))
	return shift


@frappe.whitelist()
def get_withdrawals():
	"""What was taken from the drawer of the user's open shift, for the cashier to see."""
	return cash_taken_out(_own_open_shift().name)


@frappe.whitelist(methods=["POST"])
def withdraw(amount, sent_to, password, remarks=None):
	"""Take cash from the user's own drawer. The manager of the branch gives the password."""
	from ecs_posnext.api.manager_approval import verify

	if not can_withdraw():
		frappe.throw(_("Cash cannot be taken from the drawer on this site."))
	if flt(amount) <= 0:
		frappe.throw(_("Enter the amount."))
	if sent_to not in ("custody", "treasury"):
		frappe.throw(_("Choose where the cash goes."))
	shift = _own_open_shift()
	approval = verify(password, shift.pos_profile, purpose=None)
	if not approval.get("valid"):
		return {"success": False, "message": approval.get("message") or _("Password is incorrect. Please try again.")}
	name = frappe.get_attr(frappe.get_hooks("pos_drawer_withdraw")[-1])(
		opening_shift=shift.name,
		amount=flt(amount),
		sent_to=sent_to,
		manager=approval["manager"],
		remarks=(remarks or "").strip() or None,
	)
	return {"success": True, "name": name, "manager": approval["manager"]}
