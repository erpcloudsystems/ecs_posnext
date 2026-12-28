"""The manager's password (POS Manager) for a return, a cancellation or a payment change.

The screen asks for it, but the server remembers who gave it: a request that only names a
manager is not an approval. One password covers one return, cancellation or payment change of one
order, with the wastage entry of that return. The next order needs the password again."""

import time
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


def password_of(manager):
	"""The saved password, or None. One that cannot be read (a site restored without its encryption
	key) is no password: the user is not shown the framework's message for each of them."""
	shown = len(frappe.local.message_log or [])
	try:
		return get_decrypted_password("POS Manager", manager, "password", raise_exception=False)
	finally:
		frappe.local.message_log = (frappe.local.message_log or [])[:shown]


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
	for manager in frappe.get_all("POS Manager", filters={"enabled": 1}, fields=["name", "manager_name", "user"]):
		# The password stops with the user: somebody who left cannot approve
		if not manager.user or not frappe.db.get_value("User", manager.user, "enabled"):
			continue
		profiles = frappe.get_all("POS Manager POS Profile", filters={"parent": manager.name}, pluck="pos_profile")
		if profiles and pos_profile and pos_profile not in profiles:
			continue
		if password_of(manager.name) == password:
			name = manager.manager_name or manager.name
			frappe.cache.delete_value(_key("failed"))
			if purpose:
				minutes = max(_setting("manager_approval_minutes"), 1)
				frappe.cache.set_value(
					_key(purpose),
					{"manager": name, "order": None, "done": [], "until": time.time() + minutes * 60},
					expires_in_sec=minutes * 60,
				)
			return {"valid": True, "manager": name}

	frappe.cache.set_value(_key("failed"), failed + 1, expires_in_sec=lock * 60)
	return {"valid": False}


def _approval(purpose="approval"):
	found = frappe.cache.get_value(_key(purpose), expires=True)
	return found if isinstance(found, dict) else None


def _order_of(invoice):
	"""The original order: a return and an addition belong to the order they came from."""
	from ecs_posnext.api.order_chain import order_chain_root

	if not invoice:
		return None
	return order_chain_root(frappe.db.get_value("Sales Invoice", invoice, "return_against") or invoice)


def recent_manager(purpose="approval", order=None, action="order"):
	"""The manager who gave the password to this user in the last few minutes and whose approval
	still covers this action on this order, if any."""
	found = _approval(purpose)
	if not found:
		return None
	order = _order_of(order)
	if found["order"] and order and found["order"] != order:
		return None
	if action in found["done"] and (purpose, order, action) not in (frappe.flags.get("pos_approvals_used") or ()):
		return None
	return found["manager"]


def use_approval(order, action="order", purpose="approval"):
	"""The approval is spent once the request is saved. A refused request leaves it, so the user
	can correct the return without asking the manager again."""
	order = _order_of(order)
	used = frappe.flags.get("pos_approvals_used") or set()
	if (purpose, order, action) in used:
		return
	# An order returned with its additions asks several times in the same request
	used.add((purpose, order, action))
	frappe.flags.pos_approvals_used = used
	key = _key(purpose)
	given = _approval(purpose)

	def spend():
		found = frappe.cache.get_value(key, expires=True)
		# A password given meanwhile is another approval
		if not isinstance(found, dict) or not given or found["until"] != given["until"]:
			return
		found["order"] = order
		found["done"] = [*found["done"], action]
		frappe.cache.set_value(key, found, expires_in_sec=max(int(found["until"] - time.time()), 1))

	frappe.db.after_commit.add(spend)


def approved_manager(claimed=None, required=False, order=None, action="order"):
	"""The manager to record. Refuses a name that did not give the password for this order, and,
	where one is required, an action without a manager."""
	if frappe.flags.get("pos_approval_checked"):
		return claimed or None
	manager = recent_manager(order=order, action=action)
	if claimed and claimed != manager:
		frappe.throw(
			_("The approval of {0} has expired or was used for another order. Enter the manager password again.").format(claimed),
			title=_("Approval Needed"),
		)
	if not claimed and required and _setting("require_manager_password"):
		frappe.throw(_("This needs a manager password. Do it from All Orders."), title=_("Approval Needed"))
	if claimed:
		use_approval(order, action)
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


def return_manager(original_invoice, claimed=None, action="order"):
	"""The manager of a return, or of its wastage entry. A failed delivery goes back from Need My Action without a
	password: opening that page is the permission."""
	from ecs_posnext.api.feature_access import has_feature_access

	failed_delivery = not claimed and frappe.db.exists(
		"Delivery Assignment", {"order_reference": original_invoice, "status": "Failed"}
	)
	exempt = bool(failed_delivery) and has_feature_access("need_my_action")
	return approved_manager(claimed, required=not exempt, order=original_invoice, action=action)
