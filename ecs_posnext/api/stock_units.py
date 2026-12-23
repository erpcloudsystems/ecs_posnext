"""Recipes and picks are written in any unit; stock leaves in the item's stock unit."""

import frappe
from frappe.utils import flt
from frappe.utils.caching import request_cache


@request_cache
def stock_factor(item_code, uom):
	"""How many stock units one `uom` of the item is. 1 when nothing says otherwise: older rows
	carry a unit name ("Unit", "Nos") beside a quantity that is already in stock units."""
	stock_uom = frappe.get_cached_value("Item", item_code, "stock_uom")
	if not uom or not stock_uom or uom == stock_uom:
		return 1.0
	# The item's own conversion (a variant uses its template's), else the general one (Gram, Kg)
	template = frappe.get_cached_value("Item", item_code, "variant_of")
	return (
		flt(_own_factor(item_code, uom))
		or (flt(_own_factor(template, uom)) if template else 0)
		or flt(_general_factor(uom, stock_uom))
		or 1.0
	)


def _own_factor(item_code, uom):
	return frappe.db.get_value(
		"UOM Conversion Detail", {"parent": item_code, "parenttype": "Item", "uom": uom}, "conversion_factor"
	)


def _general_factor(uom, stock_uom):
	from erpnext.stock.doctype.item.item import get_uom_conv_factor

	return get_uom_conv_factor(uom, stock_uom)


def in_stock_unit(row):
	"""Turn a packed row into its stock unit, once: afterwards its unit is the stock unit."""
	if not row.item_code:
		return row
	factor = stock_factor(row.item_code, row.get("uom"))
	if factor != 1:
		row.qty = flt(row.qty) * factor
	row.uom = frappe.get_cached_value("Item", row.item_code, "stock_uom") or row.get("uom")
	row.conversion_factor = 1.0
	return row
