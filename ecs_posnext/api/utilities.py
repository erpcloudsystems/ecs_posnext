# -*- coding: utf-8 -*-
# Copyright (c) 2024, POS Next and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import json
from frappe import _
from frappe.utils import cint


@frappe.whitelist()
def get_csrf_token():
	"""
	Get CSRF token for the current session.
	Only returns CSRF token if user is authenticated with a valid session.

	Security checks:
	- User must be authenticated (not Guest)
	- Session must be valid
	- User must be enabled
	"""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"), frappe.AuthenticationError)

	if not frappe.db.get_value("User", frappe.session.user, "enabled"):
		frappe.throw(_("User is disabled"), frappe.AuthenticationError)

	if not frappe.session.sid or frappe.session.sid == "Guest":
		frappe.throw(_("Invalid session"), frappe.AuthenticationError)

	csrf_token = frappe.sessions.get_csrf_token()

	if not csrf_token:
		frappe.throw(_("Failed to generate CSRF token"), frappe.ValidationError)

	return {
		"csrf_token": csrf_token,
		"session_id": frappe.session.sid
	}


def _parse_list_parameter(value, param_name="parameter"):
	"""
	Parse a list parameter that may come as JSON string or list.

	Args:
		value: Value to parse (string or list)
		param_name: Name of parameter for error messages

	Returns:
		list: Parsed list value
	"""
	if isinstance(value, str):
		try:
			value = value.strip()
			return json.loads(value) if value else []
		except json.JSONDecodeError as e:
			frappe.throw(_("Could not parse '{0}' as JSON: {1}").format(param_name, str(e)))

	if not isinstance(value, list):
		return []

	return value


def check_user_company():
	"""Check if the authenticated user has a company linked to them."""
	user = frappe.session.user

	permission = frappe.db.get_value(
		"User Permission",
		{"user": user, "allow": "Company"},
		["for_value"],
		as_dict=True
	)

	if permission:
		company_name = frappe.db.get_value("Company", permission.for_value, "company_name")
		return {"has_company": True, "company": company_name or ""}

	return {"has_company": False, "company": ""}


def get_wallet_payment_modes():
	"""
	Get list of Mode of Payment names that are marked as wallet payments.

	Returns:
		list: List of Mode of Payment names with is_wallet_payment=1
	"""
	return frappe.get_all(
		"Mode of Payment",
		filters={"is_wallet_payment": 1},
		pluck="name"
	)


def is_wallet_payment_mode(mode_of_payment):
	"""
	Check if a Mode of Payment is a wallet payment.

	Args:
		mode_of_payment: Mode of Payment name

	Returns:
		bool: True if the mode is a wallet payment
	"""
	if not mode_of_payment:
		return False

	return cint(frappe.get_cached_value("Mode of Payment", mode_of_payment, "is_wallet_payment"))


def returns_disabled():
	"""True when an installed app turns POS returns off with the
	``posnext_disable_returns = True`` hook (returns then go through the Desk only)."""
	return any(frappe.get_hooks("posnext_disable_returns"))


# POS screens a site's own app turns on with a hook in its hooks.py, for example
# ``posnext_last_craftsman = True``. Sites without the hook keep the POS as it was.
SITE_FEATURE_HOOKS = {
	# Scissors icon under Reports: a customer's last visits with a craftsman
	"last_craftsman": "posnext_last_craftsman",
	# Multiple Payment button in the payment dialog (part card, part cash)
	"multiple_payment": "posnext_multiple_payment",
	# A number typed in the customer search goes to the mobile field on Add
	"search_number_to_mobile": "posnext_search_number_to_mobile",
	# Birthday month picked from a grid: month number with its Arabic name
	"arabic_birthday_months": "posnext_arabic_birthday_months",
	# Customer mobile checked before saving: 11 digits or more, used once. The
	# site's own app also refuses it on the server
	"customer_mobile_check": "posnext_customer_mobile_check",
	# A new customer cannot be saved from the POS without a birthday (day and month)
	"customer_birthday_required": "posnext_customer_birthday_required",
}


def site_feature_enabled(feature):
	"""True when an installed app turns ``feature`` on with its hook (see SITE_FEATURE_HOOKS)."""
	return any(frappe.get_hooks(SITE_FEATURE_HOOKS[feature]))


def site_feature_settings():
	"""``enable_<feature>`` flags (0/1) for every SITE_FEATURE_HOOKS entry, sent with the POS settings."""
	return {
		f"enable_{feature}": 1 if site_feature_enabled(feature) else 0 for feature in SITE_FEATURE_HOOKS
	}
