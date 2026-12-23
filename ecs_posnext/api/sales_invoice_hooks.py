# Copyright (c) 2025, BrainWise and contributors
# For license information, please see license.txt

"""
Sales Invoice Hooks
Event handlers for Sales Invoice document events
"""

import json

import frappe
from frappe import _
from frappe.utils import cint

from ecs_posnext.api.offers import AllowedBranchFetcher, is_offer_allowed_for_branch


def validate(doc, method=None):
	"""
	Validate hook for Sales Invoice.
	Apply tax inclusive settings based on POS Profile configuration.
	Auto-assign loyalty program to customer if enabled.

	Args:
		doc: Sales Invoice document
		method: Hook method name (unused)
	"""
	apply_tax_inclusive(doc)
	auto_assign_loyalty_program_on_invoice(doc)
	validate_delivery_address(doc)
	enforce_offer_branch_restrictions(doc)


def _parse_pricing_rule_names(value):
	"""pricing_rules may arrive as a list, a JSON array, or a CSV string."""
	if not value:
		return []
	if isinstance(value, (list, tuple)):
		return [str(v) for v in value if v]

	text = str(value).strip()
	if text.startswith("["):
		try:
			parsed = json.loads(text)
		except (json.JSONDecodeError, TypeError, ValueError):
			return []
		return [str(v) for v in parsed if v] if isinstance(parsed, list) else []

	return [part.strip() for part in text.split(",") if part.strip()]


def enforce_offer_branch_restrictions(doc, method=None):
	"""Drop pricing rules that are not allowed at this invoice's branch.

	The POS already hides these, but ERPNext's own pricing engine ignores the
	branch, so without this an offline sync, desk entry or import could apply a
	branch-restricted offer outside its branches — the same POS/backend mismatch
	this restriction exists to prevent. A rule with no branches listed is
	unrestricted and always survives.
	"""
	items = doc.get("items") or []
	rules_per_item = [_parse_pricing_rule_names(item.get("pricing_rules")) for item in items]

	all_rules = {name for names in rules_per_item for name in names}
	if not all_rules:
		return

	branches_map = AllowedBranchFetcher.fetch(list(all_rules))
	if not branches_map:
		return  # nothing is restricted

	branch = doc.get("branch")
	disallowed = {
		name
		for name in all_rules
		if not is_offer_allowed_for_branch(branches_map.get(name), branch)
	}
	if not disallowed:
		return

	changed = False
	for item, names in zip(items, rules_per_item):
		if not any(name in disallowed for name in names):
			continue

		item.pricing_rules = ",".join(n for n in names if n not in disallowed)
		# The remaining rules can't be re-costed here, so fall back to the list
		# rate. Under-discounting is the safe direction; a branch must never get
		# a discount it isn't entitled to.
		item.discount_percentage = 0
		item.discount_amount = 0
		if item.get("price_list_rate"):
			item.rate = item.price_list_rate
		changed = True

	if changed:
		doc.calculate_taxes_and_totals()


def validate_delivery_address(doc):
	"""Require a delivery address on POS Delivery orders.

	Frontend enforces this at checkout; this is a defense-in-depth guard for any
	other path (offline sync, imports) so a Delivery invoice can never be saved
	without an address.
	"""
	if not doc.get("is_pos") or doc.get("is_return"):
		return  # a return reverses an order already delivered; it needs no address
	if (doc.get("custom_order_type") or "") != "Delivery":
		return
	if not (doc.get("customer_address") or doc.get("shipping_address_name")):
		frappe.throw(_("Delivery address is required for delivery orders."))


def _get_cached_pos_settings(pos_profile):
	"""Get POS Settings with per-request cache to avoid repeated DB queries."""
	if not pos_profile:
		return None
	cache_attr = "_pos_settings_hook_cache"
	if not hasattr(frappe.local, cache_attr):
		frappe.local._pos_settings_hook_cache = {}
	if pos_profile in frappe.local._pos_settings_hook_cache:
		return frappe.local._pos_settings_hook_cache[pos_profile]
	try:
		result = frappe.db.get_value(
			"POS Settings",
			{"pos_profile": pos_profile},
			["tax_inclusive", "enable_loyalty_program", "default_loyalty_program"],
			as_dict=True
		)
		frappe.local._pos_settings_hook_cache[pos_profile] = result
		return result
	except Exception:
		return None


def apply_tax_inclusive(doc):
	"""
	Mark taxes as inclusive based on POS Profile setting.

	This function reads the tax_inclusive setting from POS Settings
	and applies it to all taxes in the invoice (except Actual charge type).

	Args:
		doc: Sales Invoice document
	"""
	if not doc.pos_profile:
		return

	pos_settings = _get_cached_pos_settings(doc.pos_profile)
	tax_inclusive = cint(pos_settings.get("tax_inclusive", 0)) if pos_settings else 0

	has_changes = False
	for tax in doc.get("taxes", []):
		# Skip Actual charge type - these can't be inclusive
		if tax.charge_type == "Actual":
			if tax.included_in_print_rate:
				tax.included_in_print_rate = 0
				has_changes = True
			continue

		# Apply tax inclusive setting
		if tax_inclusive and not tax.included_in_print_rate:
			tax.included_in_print_rate = 1
			has_changes = True
		elif not tax_inclusive and tax.included_in_print_rate:
			tax.included_in_print_rate = 0
			has_changes = True

	# Recalculate if we made changes
	if has_changes:
		doc.calculate_taxes_and_totals()


def auto_assign_loyalty_program_on_invoice(doc):
	"""
	Auto-assign loyalty program to customer if loyalty is enabled in POS Settings
	but customer doesn't have a loyalty program yet.

	This ensures customers created before loyalty was enabled can still earn points.

	Args:
		doc: Sales Invoice document
	"""
	if not doc.is_pos or not doc.pos_profile or not doc.customer:
		return

	# Check if customer already has a loyalty program
	customer_loyalty = frappe.db.get_value("Customer", doc.customer, "loyalty_program")
	if customer_loyalty:
		return

	# Get POS Settings (cached per-request)
	pos_settings = _get_cached_pos_settings(doc.pos_profile)

	if not pos_settings:
		return

	if not cint(pos_settings.get("enable_loyalty_program")):
		return

	loyalty_program = pos_settings.get("default_loyalty_program")
	if not loyalty_program:
		return

	# Assign loyalty program to customer
	frappe.db.set_value(
		"Customer",
		doc.customer,
		"loyalty_program",
		loyalty_program,
		update_modified=False
	)


def before_cancel(doc, method=None):
	"""
	Before Cancel hook for Sales Invoice.
	Cancel any credit redemption journal entries.

	Args:
		doc: Sales Invoice document
		method: Hook method name (unused)
	"""
	try:
		from ecs_posnext.api.credit_sales import cancel_credit_journal_entries
		cancel_credit_journal_entries(doc.name)
	except Exception as e:
		frappe.log_error(
			title="Credit Sale JE Cancellation Error",
			message=f"Invoice: {doc.name}, Error: {str(e)}\n{frappe.get_traceback()}"
		)
		# Don't block invoice cancellation if JE cancellation fails
		frappe.msgprint(
			_("Warning: Some credit journal entries may not have been cancelled. Please check manually."),
			alert=True,
			indicator="orange"
		)


def create_payment_entry_on_submit(doc, method=None):
	"""
	Create and submit a Payment Entry for each payment row on POS Sales Invoice submit.
	Enqueued as a background job to avoid blocking the POS response (~3-5s savings).
	Skips silently if Payment Entries already exist for this invoice + mode of payment
	(guards against duplicate execution when multiple apps handle the same hook).

	Args:
		doc: Sales Invoice document
		method: Hook method name (unused)
	"""
	if not doc.is_pos:
		return

	if not doc.payments:
		return

	# Collect payment data for background job
	payments_data = []
	for payment in doc.payments:
		if not payment.amount or payment.amount <= 0:
			continue
		payments_data.append({
			"mode_of_payment": payment.mode_of_payment,
			"amount": payment.amount,
		})

	if not payments_data:
		return

	# Enqueue to background job - POS user gets response immediately
	frappe.enqueue(
		_create_payment_entries_background,
		queue="short",
		timeout=120,
		invoice_name=doc.name,
		customer=doc.customer,
		company=doc.company,
		debit_to=doc.debit_to,
		posting_date=str(doc.posting_date),
		payments_data=payments_data,
	)


def _create_payment_entries_background(
	invoice_name, customer, company, debit_to, posting_date, payments_data
):
	"""Background job: create and submit Payment Entries for a POS invoice."""
	try:
		for payment in payments_data:
			mode_of_payment = payment["mode_of_payment"]
			amount = payment["amount"]

			# Guard: skip if a Payment Entry already exists for this invoice + mode of payment
			existing = frappe.db.exists("Payment Entry", {
				"reference_no": invoice_name,
				"mode_of_payment": mode_of_payment,
				"party": customer,
				"docstatus": ["!=", 2]
			})
			if existing:
				continue

			# Resolve the cash/bank account linked to this mode of payment for this company
			paid_to_account = frappe.db.get_value(
				"Mode of Payment Account",
				{"parent": mode_of_payment, "company": company},
				"default_account"
			)

			if not paid_to_account:
				frappe.log_error(
					title="Error : Missing Mode of Payment Account",
					message="No account found for Mode of Payment {} in company {}".format(
						mode_of_payment, company
					)
				)
				continue

			pe = frappe.new_doc("Payment Entry")
			pe.payment_type = "Receive"
			pe.party_type = "Customer"
			pe.party = customer
			pe.company = company
			pe.posting_date = posting_date
			pe.mode_of_payment = mode_of_payment
			pe.paid_from = debit_to
			pe.paid_to = paid_to_account
			pe.paid_amount = amount
			pe.received_amount = amount
			pe.reference_no = invoice_name
			pe.reference_date = posting_date

			pe.insert(ignore_permissions=True)
			pe.submit()

		frappe.db.commit()
	except Exception as e:
		frappe.db.rollback()
		frappe.log_error(
			title="Error creating Payment Entry for Sales Invoice {}".format(invoice_name),
			message="{}\n{}".format(str(e), frappe.get_traceback())
		)


def cancel_payment_entries_on_cancel(doc, method=None):
	"""
	Cancel all submitted Payment Entries linked to this POS Sales Invoice.

	Args:
		doc: Sales Invoice document
		method: Hook method name (unused)
	"""
	try:
		if not doc.is_pos:
			return

		pe_list = frappe.get_all(
			"Payment Entry",
			filters={
				"reference_no": doc.name,
				"party": doc.customer,
				"docstatus": 1
			},
			fields=["name"]
		)

		for pe_row in pe_list:
			pe_doc = frappe.get_doc("Payment Entry", pe_row.name)
			pe_doc.cancel()

	except Exception as e:
		frappe.log_error(
			title="Error cancelling Payment Entry for Sales Invoice {}".format(doc.name),
			message="{}\n{}".format(str(e), frappe.get_traceback())
		)


def mirror_return_packed_items(doc, method=None):
	"""A return puts back exactly what its sale took out of stock.

	Stock moves only through packed_items (CustomSalesInvoice.get_item_list), so the
	return's packed rows are rebuilt from the ORIGINAL sale's packed rows — components
	at every combo level, recipes, add-ons and packaging — scaled per line by the share
	of that line being returned. Whatever the return path copied or rebuilt (the whole
	invoice's rows on a partial return, nothing at all, the combo item itself) is
	replaced, so every return path reverses the same quantities.
	"""
	if not doc.get("is_return") or not doc.get("return_against"):
		return

	from collections import Counter

	from frappe.utils import cstr, flt

	from ecs_posnext.api.invoices import PACKAGING_ROW_PREFIX

	orig_lines = frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": doc.return_against, "parenttype": "Sales Invoice"},
		fields=["name", "item_code", "qty", "posa_row_id"],
	)
	orig_packed = frappe.get_all(
		"Packed Item",
		filters={"parent": doc.return_against, "parenttype": "Sales Invoice"},
		fields=["item_code", "item_name", "parent_item", "qty", "uom", "conversion_factor",
			"warehouse", "batch_no", "posa_row_id"],
		order_by="idx",
	)
	if not orig_lines or not orig_packed:
		return  # the sale deducted nothing through packed items — nothing to mirror

	by_name = {line.name: line for line in orig_lines}
	codes = Counter(line.item_code for line in orig_lines)

	rows = []
	for line in doc.get("items") or []:
		orig = by_name.get(line.get("sales_invoice_item"))
		if not orig and codes.get(line.item_code) == 1:
			orig = next(o for o in orig_lines if o.item_code == line.item_code)
		if not orig or not flt(orig.qty):
			return  # can't tell which sale line this is — leave the return as it was built

		row_id = cstr(orig.posa_row_id)
		if row_id:
			own = [p for p in orig_packed if p.posa_row_id in (row_id, PACKAGING_ROW_PREFIX + row_id)]
		elif codes.get(orig.item_code) == 1:
			own = [p for p in orig_packed if p.parent_item == orig.item_code]
		else:
			return

		ratio = abs(flt(line.qty)) / abs(flt(orig.qty))
		new_row_id = cstr(line.get("posa_row_id")) or row_id
		for p in own:
			is_packaging = cstr(p.posa_row_id).startswith(PACKAGING_ROW_PREFIX)
			rows.append({
				"parent_item": p.parent_item or line.item_code,
				"item_code": p.item_code,
				"item_name": p.item_name,
				"qty": -abs(flt(p.qty)) * ratio,
				"uom": p.uom,
				"conversion_factor": p.conversion_factor or 1.0,
				"warehouse": p.warehouse,
				"batch_no": p.batch_no,
				"posa_row_id": (PACKAGING_ROW_PREFIX + new_row_id) if is_packaging else new_row_id,
				"rate": 0,
			})

	# ERPNext has already set the cost of the rows replaced here; without it the stock would come back worth 0
	costs = _cost_when_sold(doc.return_against)
	doc.set("packed_items", [])
	for row in rows:
		row["incoming_rate"] = costs.get((row["item_code"], row["warehouse"])) or 0
		doc.append("packed_items", row)


def _cost_when_sold(invoice):
	"""{(item, warehouse): what one stock unit of it was worth when this order took it out}"""
	from frappe.utils import flt

	taken = {}
	for sle in frappe.get_all(
		"Stock Ledger Entry",
		filters={"voucher_type": "Sales Invoice", "voucher_no": invoice, "is_cancelled": 0},
		fields=["item_code", "warehouse", "actual_qty", "stock_value_difference"],
	):
		total = taken.setdefault((sle.item_code, sle.warehouse), [0.0, 0.0])
		total[0] += flt(sle.actual_qty)
		total[1] += flt(sle.stock_value_difference)
	return {key: abs(value / qty) for key, (qty, value) in taken.items() if qty}


def settle_return_against_original(doc, method=None):
	"""Every return settles on the invoice it reverses, whichever path created it.

	ERPNext defaults update_outstanding_for_self to 1, so a return made from the desk,
	a branch return request, the Call Center or the wastage flow kept its credit on
	itself while its refund (and the original's balance) stayed on the original — the
	original showed "Partly Paid" and the customer a debt that does not exist. With the
	flag off, the credit and any refund both post against the original, as the POS
	return path already did: a fully refunded paid invoice stays settled, an unpaid one
	is reduced by what was returned, and a return still to be refunded leaves the
	customer in credit, never in debt.
	"""
	if doc.get("is_return") and doc.get("return_against") and doc.get("update_outstanding_for_self"):
		doc.update_outstanding_for_self = 0


def clear_settled_return_outstanding(doc, method=None):
	"""A return settled on its original shows no balance of its own.

	With update_outstanding_for_self off, the return's credit (and any refund) posts
	against the original invoice; nothing is ever booked against the return itself. For
	a POS return ERPNext still computed grand total − paid (e.g. −100 for an unpaid
	original), a figure the ledger never moves — so set it to 0, as ERPNext already does
	for non-POS returns. Later entries against the return (a refund paid afterwards)
	update it from the ledger as usual.
	"""
	if doc.get("is_return") and doc.get("return_against") and not doc.get("update_outstanding_for_self"):
		doc.outstanding_amount = 0


def inherit_return_order_and_payment_type(doc, method=None):
	"""A new return keeps the order type and the payment type of the invoice it reverses.

	The POS return dialog sends neither, so the field default (Pickup) was stored on every
	return, even for a Delivery order. The payment type is the original's CURRENT value
	(it follows the method the customer really paid with, see sync_payment_type).
	"""
	if not (doc.get("is_return") and doc.get("return_against") and (doc.is_new() or not doc.get("name"))):
		return
	original = frappe.db.get_value(
		"Sales Invoice",
		doc.return_against,
		["custom_order_type", "custom_payment_type"],
		as_dict=True,
	)
	if not original:
		return
	if original.custom_order_type and doc.meta.has_field("custom_order_type"):
		doc.custom_order_type = original.custom_order_type
	if doc.meta.has_field("custom_payment_type"):
		doc.custom_payment_type = original.custom_payment_type


# Mode of Payment name -> Sales Invoice custom_payment_type option. Mode names carry a
# branch suffix ("Cash On Delivery Smouha", "Insta pay Sedi Beshr"), so match by keyword.
# Cash-like and card-like options are interchangeable families: a driver collecting a
# "Cash on delivery" order into the plain "Cash" mode is still cash on delivery.
_CASH_TYPES = ("Cash on delivery", "Cash", "Cash Talabat")
_CARD_TYPES = ("Credit Card", "Credit Card on delivary")


def payment_type_for_mode(mode_of_payment):
	"""The custom_payment_type option that describes a Mode of Payment, or None."""
	mode = (mode_of_payment or "").lower()
	if not mode:
		return None
	on_delivery = "on deliv" in mode
	is_card = "credit" in mode or "card" in mode or "visa" in mode
	if "insta" in mode:
		return "Insta Pay"
	if "vodafone" in mode:
		return "Vodafone Cash"
	if "talabat" in mode:
		return None if is_card else "Cash Talabat"
	if is_card:
		return "Credit Card on delivary" if on_delivery else "Credit Card"
	if "cash" in mode:
		return "Cash on delivery" if on_delivery else "Cash"
	return None


def _same_payment_family(a, b):
	return (a in _CASH_TYPES and b in _CASH_TYPES) or (a in _CARD_TYPES and b in _CARD_TYPES)


def sync_payment_type(invoice_name, mode_of_payment, source=None):
	"""Make the invoice (and its returns) show the payment method actually used.

	Writes straight to the database - a submitted invoice cannot be saved by the POS user,
	and a full save would re-run every guard (closed business day ...) just to change a
	label - but records who changed it: a Version row (shown in the invoice timeline).
	Returns the new value, or None when nothing changed.
	"""
	new_type = payment_type_for_mode(mode_of_payment)
	if not new_type:
		return None
	inv = frappe.db.get_value(
		"Sales Invoice", invoice_name, ["custom_payment_type", "docstatus", "is_return"], as_dict=True
	)
	if not inv or inv.docstatus != 1 or inv.is_return:
		return None
	old_type = inv.custom_payment_type or ""
	if old_type == new_type or _same_payment_family(old_type, new_type):
		return None

	returns = frappe.get_all(
		"Sales Invoice",
		filters={"return_against": invoice_name, "is_return": 1, "docstatus": 1},
		pluck="name",
	)
	names = [invoice_name, *returns]
	for name in names:
		previous = frappe.db.get_value("Sales Invoice", name, "custom_payment_type") or ""
		if previous == new_type:
			continue
		frappe.db.set_value("Sales Invoice", name, "custom_payment_type", new_type, update_modified=False)
		_record_payment_type_change(name, previous, new_type, source)
	return new_type


def _record_payment_type_change(invoice_name, old, new, source=None):
	"""Version row (who / when / old -> new) so the original value is never lost."""
	data = {
		"changed": [["custom_payment_type", old or None, new]],
		"added": [],
		"removed": [],
		"row_changed": [],
		"data_import": None,
		"updater_reference": {"reference_doctype": "Payment Entry", "reference_name": source}
		if source
		else None,
	}
	frappe.get_doc(
		{
			"doctype": "Version",
			"ref_doctype": "Sales Invoice",
			"docname": invoice_name,
			"data": frappe.as_json(data, indent=None),
		}
	).insert(ignore_permissions=True)


def sync_payment_type_from_payment_entry(doc, method=None):
	"""Payment Entry on_submit: a collection against an invoice paid with another method
	(insta pay, vodafone cash, card ...) updates the invoice's payment type."""
	if doc.get("payment_type") != "Receive" or doc.get("party_type") != "Customer":
		return
	try:
		for ref in doc.get("references") or []:
			if ref.reference_doctype == "Sales Invoice" and ref.reference_name:
				sync_payment_type(ref.reference_name, doc.get("mode_of_payment"), source=doc.name)
	except Exception:
		# never block a collection because a label could not be updated
		frappe.log_error(title="Payment type sync failed", message=frappe.get_traceback())


def sync_payment_type_on_submit(doc, method=None):
	"""Sales Invoice on_submit: an order paid in full through its own payment rows (e.g.
	edited in Take Action) shows the method of the largest row, not a stale expected type."""
	if doc.get("is_return") or not doc.get("custom_payment_type"):
		return
	if frappe.utils.flt(doc.get("outstanding_amount")) > 0.01:
		return  # still to collect: the expected type is still the right one
	rows = [p for p in (doc.get("payments") or []) if frappe.utils.flt(p.amount) > 0]
	if not rows:
		return
	top = max(rows, key=lambda p: frappe.utils.flt(p.amount))
	try:
		sync_payment_type(doc.name, top.mode_of_payment)
	except Exception:
		frappe.log_error(title="Payment type sync failed", message=frappe.get_traceback())


# --- Talabat orders: only Cash or the Talabat card ---------------------------------------
# A Talabat order is settled in cash (the Talabat driver hands it over) or by the
# aggregator's own card mode ("Credit Card Talabat"). Insta pay, Vodafone cash, plain
# cards, hospitality ... are never valid for it. Mode names carry branch suffixes, so match
# by keyword, like payment_type_for_mode.
def is_talabat_payment_mode_allowed(mode_of_payment):
	mode = (mode_of_payment or "").lower()
	if not mode:
		return True
	if "talabat" in mode:
		return True
	return payment_type_for_mode(mode_of_payment) in _CASH_TYPES


def is_payment_mode_allowed_for_order_type(mode_of_payment, order_type):
	"""Talabat orders: Cash / Talabat card only. Every other order: never a Talabat mode
	("Credit Card Talabat" is the aggregator's own card, only valid on Talabat orders)."""
	if (order_type or "").strip().lower() == "talabat":
		return is_talabat_payment_mode_allowed(mode_of_payment)
	return "talabat" not in (mode_of_payment or "").lower()


def throw_if_mode_not_allowed(mode_of_payment, order_type, invoice_name):
	if is_payment_mode_allowed_for_order_type(mode_of_payment, order_type):
		return
	if (order_type or "").strip().lower() == "talabat":
		_throw_talabat_mode(mode_of_payment, invoice_name)
	frappe.throw(
		_("{0} can only be used on Talabat orders. Order {1} is not a Talabat order.").format(
			mode_of_payment, invoice_name
		),
		title=_("Payment Method Not Allowed"),
	)


def _throw_talabat_mode(mode_of_payment, invoice_name):
	frappe.throw(
		_("Talabat order {0} can only be paid with Cash or Credit Card Talabat, not {1}.").format(
			invoice_name, mode_of_payment
		),
		title=_("Payment Method Not Allowed for Talabat"),
	)


def validate_talabat_payment_modes(doc, method=None):
	"""Sales Invoice validate: a Talabat order's own payment rows must be Cash / Talabat card."""
	if doc.get("is_return"):
		return
	for row in doc.get("payments") or []:
		if frappe.utils.flt(row.amount) > 0:
			throw_if_mode_not_allowed(row.mode_of_payment, doc.get("custom_order_type"), doc.get("name") or "")


def validate_talabat_payment_entry(doc, method=None):
	"""Payment Entry validate: a collection against a Talabat invoice must be Cash / Talabat card."""
	if doc.get("payment_type") != "Receive" or doc.get("party_type") != "Customer":
		return
	for ref in doc.get("references") or []:
		if ref.reference_doctype != "Sales Invoice" or not ref.reference_name:
			continue
		inv = frappe.db.get_value(
			"Sales Invoice", ref.reference_name, ["custom_order_type", "is_return"], as_dict=True
		)
		if inv and not inv.is_return:
			throw_if_mode_not_allowed(doc.get("mode_of_payment"), inv.custom_order_type, ref.reference_name)
