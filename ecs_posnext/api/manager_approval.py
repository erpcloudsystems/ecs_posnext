"""The manager's password (POS Manager) for a return, a cancellation or a payment change.

The screen asks for it, but the server remembers who gave it: a request that only names a
manager is not an approval."""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password

SETTINGS = "POS Return Settings"
DEFAULTS = {
	"require_manager_password": 1,
	"manager_approval_minutes": 15,
	"password_attempts": 5,
	"password_lock_minutes": 10,
	"require_return_handling": 1,
}


def _setting(fieldname):
	"""Read from tabSingles: a field never saved keeps its default instead of reading as 0."""
	row = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype` = %s AND `field` = %s", (SETTINGS, fieldname)
	)
	value = row[0][0] if row else None
	return DEFAULTS[fieldname] if value in (None, "") else cint(value)


def _key(kind):
	return f"pos_manager_{kind}:{frappe.session.user}"


def verify(password, pos_profile=None, purpose="approval"):
	"""Match the password to a manager of this POS Profile and remember the approval for that
	purpose only. Without a purpose nothing is remembered: it is used at once."""
	password = (password or "").strip()
	if not password:
		return {"valid": False}

	limit = _setting("password_attempts")
	lock = max(_setting("password_lock_minutes"), 1)
	failed = cint(frappe.cache.get_value(_key("failed"), expires=True))
	if limit and failed >= limit:
		return {"valid": False, "message": _("Too many wrong passwords. Try again in {0} minutes.").format(lock)}

	# The shift the user works on decides, not the profile the screen sends
	pos_profile = (
		frappe.db.get_value(
			"POS Opening Shift", {"user": frappe.session.user, "status": "Open", "docstatus": 1}, "pos_profile",
			order_by="creation desc",
		)
		or pos_profile
	)
	for manager in frappe.get_all("POS Manager", filters={"enabled": 1}, fields=["name", "manager_name"]):
		profiles = frappe.get_all("POS Manager POS Profile", filters={"parent": manager.name}, pluck="pos_profile")
		if profiles and pos_profile and pos_profile not in profiles:
			continue
		if get_decrypted_password("POS Manager", manager.name, "password", raise_exception=False) == password:
			name = manager.manager_name or manager.name
			frappe.cache.delete_value(_key("failed"))
			if purpose:
				frappe.cache.set_value(
					_key(purpose), name, expires_in_sec=max(_setting("manager_approval_minutes"), 1) * 60
				)
			return {"valid": True, "manager": name}

	frappe.cache.set_value(_key("failed"), failed + 1, expires_in_sec=lock * 60)
	return {"valid": False}


def recent_manager(purpose="approval"):
	"""The manager who gave the password to this user in the last few minutes, if any."""
	return frappe.cache.get_value(_key(purpose), expires=True)


def approved_manager(claimed=None, required=False):
	"""The manager to record. Refuses a name that did not give the password, and, where one is
	required, an action without a manager."""
	if frappe.flags.get("pos_approval_checked"):
		return claimed or None
	manager = recent_manager()
	if claimed and claimed != manager:
		frappe.throw(_("The approval of {0} has expired. Enter the manager password again.").format(claimed))
	if not claimed and required and _setting("require_manager_password"):
		frappe.throw(_("This needs a manager password. Do it from All Orders."), title=_("Approval Needed"))
	return claimed or None


@contextmanager
def approval_checked():
	"""The approval was checked by the caller: what runs inside is done in its name."""
	before = frappe.flags.get("pos_approval_checked")
	frappe.flags.pos_approval_checked = True
	try:
		yield
	finally:
		frappe.flags.pos_approval_checked = before


def is_checked():
	return bool(frappe.flags.get("pos_approval_checked"))


def return_manager(original_invoice, claimed=None):
	"""The manager of a return. A failed delivery goes back from Need My Action without a
	password: opening that page is the permission."""
	from ecs_posnext.api.feature_access import has_feature_access

	failed_delivery = not claimed and frappe.db.exists(
		"Delivery Assignment", {"order_reference": original_invoice, "status": "Failed"}
	)
	exempt = bool(failed_delivery) and has_feature_access("need_my_action")
	return approved_manager(claimed, required=not exempt)
