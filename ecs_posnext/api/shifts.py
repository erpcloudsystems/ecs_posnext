# -*- coding: utf-8 -*-
# Copyright (c) 2024, POS Next and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import json
import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, nowtime, get_datetime
from ecs_posnext.api.utilities import get_wallet_payment_modes


@frappe.whitelist()
def get_opening_dialog_data():
	"""Get data required for opening shift dialog"""
	data = {}

	# Get POS Profiles where current user is defined in POS Profile User table
	pos_profiles_data = frappe.db.sql(
		"""
		SELECT DISTINCT p.name, p.company, p.currency, p.warehouse, p.selling_price_list
		FROM `tabPOS Profile` p
		INNER JOIN `tabPOS Profile User` u ON u.parent = p.name
		WHERE p.disabled = 0 AND u.user = %s
		ORDER BY p.name
		""",
		frappe.session.user,
		as_dict=1,
	)

	data["pos_profiles_data"] = pos_profiles_data

	# Derive companies from accessible POS Profiles
	company_names = []
	for profile in pos_profiles_data:
		if profile.company and profile.company not in company_names:
			company_names.append(profile.company)
	data["companies"] = [{"name": c} for c in company_names]

	# Get payment methods for POS profiles (exclude wallet payment methods)
	pos_profiles_list = [p.name for p in pos_profiles_data]

	if pos_profiles_list:
		# Exclude wallet payment modes from opening balance
		wallet_modes = get_wallet_payment_modes()

		payment_filters = {"parent": ["in", pos_profiles_list]}
		if wallet_modes:
			payment_filters["mode_of_payment"] = ["not in", wallet_modes]

		data["payments_method"] = frappe.get_list(
			"POS Payment Method",
			filters=payment_filters,
			fields=["*"],
			limit_page_length=0,
			order_by="parent",
			ignore_permissions=True,
		)

		# Set currency from pos profile
		for mode in data["payments_method"]:
			mode["currency"] = frappe.get_cached_value("POS Profile", mode["parent"], "currency")
	else:
		data["payments_method"] = []

	return data


# ---------------------------------------------------------------------------
# Shift handover: several cashiers work one shift, one at a time.
# The current cashier of an open shift is the to_user of its latest
# POS Shift Handover, or the opening user when it was never handed over.
# ---------------------------------------------------------------------------

_CURRENT_CASHIER_SQL = """
	COALESCE(
		(SELECT h.to_user FROM `tabPOS Shift Handover` h
		 WHERE h.pos_opening_shift = os.name
		 ORDER BY h.creation DESC LIMIT 1),
		os.user
	)
"""

_OPEN_SHIFT_SQL = """
	os.docstatus = 1 AND os.status = 'Open' AND IFNULL(os.pos_closing_shift, '') = ''
"""


def _handover_enabled():
	"""False until the POS Shift Handover doctype has been installed (migrate)."""
	return frappe.db.table_exists("POS Shift Handover")


def get_current_cashier(pos_opening_shift):
	"""The user currently working the shift."""
	if _handover_enabled():
		to_user = frappe.db.get_value(
			"POS Shift Handover",
			{"pos_opening_shift": pos_opening_shift},
			"to_user",
			order_by="creation desc",
		)
		if to_user:
			return to_user
	return frappe.db.get_value("POS Opening Shift", pos_opening_shift, "user")


def get_open_shift_for_user(user=None):
	"""Name of the open shift this user currently holds (opened by them and not
	handed over, or handed over to them), latest first."""
	user = user or frappe.session.user
	if not _handover_enabled():
		return frappe.db.get_value(
			"POS Opening Shift",
			{"user": user, "pos_closing_shift": ["is", "not set"], "docstatus": 1, "status": "Open"},
			"name",
			order_by="period_start_date desc",
		)
	rows = frappe.db.sql(
		f"""
		SELECT os.name FROM `tabPOS Opening Shift` os
		WHERE {_OPEN_SHIFT_SQL} AND {_CURRENT_CASHIER_SQL} = %(user)s
		ORDER BY os.period_start_date DESC
		LIMIT 1
		""",
		{"user": user},
	)
	return rows[0][0] if rows else None


def assert_shift_holder(pos_opening_shift, user=None):
	"""Block a sale on a shift that has been handed over to another cashier
	(e.g. a browser still open with the previous cashier's session)."""
	if not pos_opening_shift or not _handover_enabled():
		return
	user = user or frappe.session.user
	if user == "Administrator":
		return
	current = get_current_cashier(pos_opening_shift)
	if current and current != user:
		frappe.throw(
			_("Shift {0} is now with {1}. Take over the shift to continue selling.").format(
				frappe.bold(pos_opening_shift), frappe.bold(_user_label(current))
			),
			title=_("Shift Handed Over"),
		)


def _user_label(user):
	return frappe.db.get_value("User", user, "full_name") or user


def _profile_users(pos_profile):
	return set(frappe.get_all("POS Profile User", filters={"parent": pos_profile}, pluck="user"))


@frappe.whitelist()
def get_takeover_shifts():
	"""Open shifts on the current user's POS Profiles that another cashier holds."""
	if not _handover_enabled():
		return []
	user = frappe.session.user
	rows = frappe.db.sql(
		f"""
		SELECT os.name, os.pos_profile, os.user AS opened_by, os.period_start_date,
			{_CURRENT_CASHIER_SQL} AS current_cashier
		FROM `tabPOS Opening Shift` os
		INNER JOIN `tabPOS Profile User` pu ON pu.parent = os.pos_profile AND pu.user = %(user)s
		INNER JOIN `tabPOS Profile` p ON p.name = os.pos_profile AND p.disabled = 0
		WHERE {_OPEN_SHIFT_SQL}
		HAVING current_cashier != %(user)s
		ORDER BY os.period_start_date DESC
		""",
		{"user": user},
		as_dict=True,
	)
	for r in rows:
		r.opened_by_name = _user_label(r.opened_by)
		r.current_cashier_name = _user_label(r.current_cashier)
		r.period_start_date = str(r.period_start_date)
		# Cash the current cashier declared when signing out (None if they did not)
		declaration = _pending_declaration(r.name, r.current_cashier)
		r.declared_cash = declaration.declared_cash if declaration else None
		r.declared_at = str(declaration.declared_at) if declaration else None
	return rows


# ---------------------------------------------------------------------------
# Drawer cash at handover: the outgoing cashier declares the cash at sign out,
# the incoming cashier confirms (or corrects) it when taking over.
# ---------------------------------------------------------------------------


def _declarations_enabled():
	return frappe.db.table_exists("POS Shift Cash Declaration")


def _expected_drawer_cash(pos_opening_shift):
	"""Opening cash + net cash collected on the shift so far (all cashiers)."""
	from ecs_posnext.pos_next.doctype.pos_closing_shift.pos_closing_shift import get_cashier_summary

	opening = frappe.db.sql(
		"""
		SELECT COALESCE(SUM(d.amount), 0)
		FROM `tabPOS Opening Shift Detail` d
		INNER JOIN `tabMode of Payment` mop ON mop.name = d.mode_of_payment AND mop.type = 'Cash'
		WHERE d.parent = %s
		""",
		pos_opening_shift,
	)[0][0]
	collected = sum(flt(r.cash_collected) for r in get_cashier_summary(pos_opening_shift))
	return flt(flt(opening) + collected, 2)


def _holder_since(pos_opening_shift, user):
	"""When `user` got the shift: their latest handover-in, else the shift start."""
	since = frappe.db.get_value(
		"POS Shift Handover",
		{"pos_opening_shift": pos_opening_shift, "to_user": user},
		"creation",
		order_by="creation desc",
	)
	return since or frappe.db.get_value("POS Opening Shift", pos_opening_shift, "creation")


def _pending_declaration(pos_opening_shift, user):
	"""Latest sign-out cash declaration `user` made on the shift since they got it."""
	if not (user and _declarations_enabled()):
		return None
	rows = frappe.get_all(
		"POS Shift Cash Declaration",
		filters={
			"pos_opening_shift": pos_opening_shift,
			"cashier": user,
			"creation": [">=", _holder_since(pos_opening_shift, user)],
		},
		fields=["name", "declared_cash", "declared_at"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


@frappe.whitelist()
def declare_sign_out_cash(pos_opening_shift, declared_cash):
	"""Signing out without closing: record the cash the cashier says is in the drawer."""
	if not _declarations_enabled():
		return None  # not installed yet: sign out as before
	user = frappe.session.user
	if declared_cash in (None, ""):
		frappe.throw(_("Enter the cash in the drawer"))
	declared_cash = flt(declared_cash, 2)
	if declared_cash < 0:
		frappe.throw(_("Cash cannot be negative"))

	shift = frappe.db.get_value(
		"POS Opening Shift", pos_opening_shift, ["name", "status", "docstatus", "pos_profile"], as_dict=True
	)
	if not shift or shift.docstatus != 1 or shift.status != "Open":
		frappe.throw(_("Shift {0} is no longer open.").format(frappe.bold(pos_opening_shift)))
	if get_current_cashier(shift.name) != user:
		frappe.throw(_("You no longer hold shift {0}.").format(frappe.bold(shift.name)))

	doc = frappe.get_doc(
		{
			"doctype": "POS Shift Cash Declaration",
			"pos_opening_shift": shift.name,
			"pos_profile": shift.pos_profile,
			"cashier": user,
			"declared_cash": declared_cash,
			"expected_cash": _expected_drawer_cash(shift.name),
			"declared_at": get_datetime(),
		}
	).insert(ignore_permissions=True)
	return {"name": doc.name, "declared_cash": declared_cash}


@frappe.whitelist()
def take_over_shift(pos_opening_shift, counted_cash=None, cash_confirmed=0):
	"""Hand the open shift over to the current user (same shift, same drawer).

	The new cashier confirms the cash the previous cashier declared at sign out
	(cash_confirmed=1), or enters what they counted in the drawer (counted_cash)."""
	if not _handover_enabled():
		frappe.throw(_("Shift handover is not installed yet. Please ask the administrator to run migrate."))
	user = frappe.session.user

	shift = frappe.db.get_value(
		"POS Opening Shift",
		pos_opening_shift,
		["name", "docstatus", "status", "pos_closing_shift", "pos_profile"],
		as_dict=True,
		for_update=True,
	)
	if not shift or shift.docstatus != 1 or shift.status != "Open" or shift.pos_closing_shift:
		frappe.throw(_("Shift {0} is no longer open.").format(frappe.bold(pos_opening_shift)))
	if user not in _profile_users(shift.pos_profile):
		frappe.throw(_("You are not a cashier of POS Profile {0}.").format(frappe.bold(shift.pos_profile)))

	current = get_current_cashier(shift.name)
	if current == user:
		return check_opening_shift(user)

	own = get_open_shift_for_user(user)
	if own and own != shift.name:
		frappe.throw(
			_("You already hold open shift {0}. Close it before taking over another shift.").format(frappe.bold(own))
		)

	handover = {
		"doctype": "POS Shift Handover",
		"pos_opening_shift": shift.name,
		"pos_profile": shift.pos_profile,
		"from_user": current,
		"to_user": user,
		"handover_time": get_datetime(),
	}

	if _declarations_enabled():
		declaration = _pending_declaration(shift.name, current)
		confirmed = bool(cint(cash_confirmed)) and bool(declaration)
		if confirmed:
			counted = flt(declaration.declared_cash, 2)
		elif counted_cash in (None, ""):
			frappe.throw(_("Count the cash in the drawer before taking over the shift."))
		else:
			counted = flt(counted_cash, 2)
			if counted < 0:
				frappe.throw(_("Cash cannot be negative"))
		declared = flt(declaration.declared_cash, 2) if declaration else None
		handover.update(
			{
				"declared_cash": declared,
				"counted_cash": counted,
				"cash_confirmed": 1 if confirmed or (declaration and counted == declared) else 0,
				"cash_difference": flt(counted - declared, 2) if declaration else None,
				"expected_cash": _expected_drawer_cash(shift.name),
				"cash_declaration": declaration.name if declaration else None,
			}
		)

	frappe.get_doc(handover).insert(ignore_permissions=True)

	# Tell the previous cashier's open POS screens that the shift moved on.
	frappe.publish_realtime(
		"pos_shift_handed_over",
		{"pos_opening_shift": shift.name, "to_user": user, "to_user_name": _user_label(user)},
		user=current,
		after_commit=True,
	)
	return check_opening_shift(user)


@frappe.whitelist()
def check_opening_shift(user=None):
	"""Open shift the user currently holds (opened by them or handed over to them)."""
	if not user:
		user = frappe.session.user

	shift_name = get_open_shift_for_user(user)
	if not shift_name:
		return None

	data = {}
	data["pos_opening_shift"] = frappe.get_doc("POS Opening Shift", shift_name)
	data["pos_profile"] = frappe.get_doc("POS Profile", data["pos_opening_shift"].pos_profile)
	data["company"] = frappe.get_doc("Company", data["pos_profile"].company)
	# Who opened the shift, when it was handed over to someone else
	data["opened_by"] = data["pos_opening_shift"].user
	data["opened_by_name"] = _user_label(data["opened_by"])
	# Include server timestamp so frontend can compute shift duration
	# without timezone mismatch (period_start_date is in server timezone)
	data["server_now"] = str(get_datetime())

	return data


@frappe.whitelist()
def create_opening_shift(pos_profile, company, balance_details):
	"""Create a new POS Opening Shift"""
	balance_details = json.loads(balance_details) if isinstance(balance_details, str) else balance_details

	# Check if user already has an open shift
	existing_shift = check_opening_shift(frappe.session.user)
	if existing_shift:
		frappe.throw(_("You already have an open shift: {0}").format(existing_shift["pos_opening_shift"].name))

	new_pos_opening = frappe.get_doc(
		{
			"doctype": "POS Opening Shift",
			"period_start_date": get_datetime(),
			"posting_date": nowdate(),
			"posting_time": nowtime(),
			"user": frappe.session.user,
			"pos_profile": pos_profile,
			"company": company,
			"status": "Open",
		}
	)

	# Add balance details - map opening_amount to amount
	formatted_balance_details = []
	for detail in balance_details:
		formatted_balance_details.append({
			"mode_of_payment": detail.get("mode_of_payment"),
			"amount": detail.get("opening_amount", 0)
		})

	new_pos_opening.set("balance_details", formatted_balance_details)
	new_pos_opening.insert(ignore_permissions=True)
	new_pos_opening.submit()

	data = {}
	data["pos_opening_shift"] = new_pos_opening.as_dict()
	data["pos_profile"] = frappe.get_doc("POS Profile", pos_profile)
	data["company"] = frappe.get_doc("Company", company)

	return data


@frappe.whitelist()
def get_closing_shift_data(opening_shift):
	"""Get data for closing shift"""
	from ecs_posnext.pos_next.doctype.pos_closing_shift.pos_closing_shift import make_closing_shift_from_opening

	try:
		# Get the opening shift document
		opening_shift_doc = frappe.get_doc("POS Opening Shift", opening_shift)

		# Convert to dict with proper datetime serialization
		opening_shift_dict = opening_shift_doc.as_dict()
		opening_shift_json = json.dumps(opening_shift_dict, default=str)

		# Create closing shift from opening shift (returns a dict)
		closing_data = make_closing_shift_from_opening(opening_shift_json)

		# Ensure datetime values are JSON serializable
		return json.loads(json.dumps(closing_data, default=str))
	except Exception as e:
		frappe.log_error(frappe.get_traceback(), "Get Closing Shift Data Error")
		frappe.throw(_("Error getting closing shift data: {0}").format(str(e)))


@frappe.whitelist()
def submit_closing_shift(closing_shift):
	"""Submit closing shift"""
	from ecs_posnext.pos_next.doctype.pos_closing_shift.pos_closing_shift import submit_closing_shift as submit_shift

	try:
		# closing_shift is already a JSON string from frontend
		# If it's a dict, convert to JSON string
		if isinstance(closing_shift, dict):
			closing_shift = json.dumps(closing_shift)

		result = submit_shift(closing_shift)
		return {"name": result, "status": "success"}
	except Exception as e:
		frappe.log_error(frappe.get_traceback(), "Submit Closing Shift Error")
		frappe.throw(_("Error submitting closing shift: {0}").format(str(e)))
