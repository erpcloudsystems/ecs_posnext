# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""What the Product Editor page needs beyond reading and saving one Item: a code for a new item,
the recipe, the state of the items used inside a combo, and the checks before saving."""

import json
import re
from collections import Counter

import frappe
from frappe import _
from frappe.utils import cint, flt

from ecs_posnext.api.feature_access import require_feature


@frappe.whitelist()
def suggest_item_code(item_group, family=None):
	"""{code, families}. An installed app may own the item codes (hook `pos_item_code`); `families` then
	lists the code families to choose from first. Without one, the code follows the group's items."""
	require_feature("product_editor")
	for method in frappe.get_hooks("pos_item_code"):
		return frappe.get_attr(method)(item_group, family)
	return {"code": _next_in_series(item_group), "families": []}


def _next_in_series(item_group):
	"""The next code of the group's most used series (BRW-SAU-011 after BRW-SAU-010), or ''."""
	series, width = Counter(), {}
	for code in frappe.get_all("Item", filters={"item_group": item_group, "has_variants": 0}, pluck="name"):
		match = re.match(r"^(.*?\D)(\d{2,})$", code)
		if match:
			series[match[1]] += 1
			width[match[1]] = max(width.get(match[1], 0), len(match[2]))
	if not series:
		return ""
	prefix = series.most_common(1)[0][0]
	# The series may be used by other groups too: the number must be free everywhere
	numbers = [
		cint(code[len(prefix):])
		for code in frappe.get_all("Item", filters={"name": ["like", prefix.replace("%", "") + "%"]}, pluck="name")
		if code[len(prefix):].isdigit()
	]
	return prefix + str(max(numbers) + 1).zfill(width[prefix])


@frappe.whitelist()
def get_items_state(item_codes):
	"""{item: {disabled, stock, recipe}} for the options of a combo. An item that is not here does
	not exist. `recipe`: selling it takes something out of stock."""
	require_feature("product_editor")
	codes = json.loads(item_codes) if isinstance(item_codes, str) else (item_codes or [])
	return _items_state(codes)


def _items_state(codes):
	codes = list({c for c in codes if c})
	if not codes:
		return {}
	bundles = set(frappe.get_all("Product Bundle", filters={"new_item_code": ["in", codes]}, pluck="new_item_code"))
	combos = set(
		frappe.get_all("Combo Component", filters={"parent": ["in", codes], "parenttype": "Item"}, pluck="parent")
	)
	return {
		row.name: {
			"item_name": row.item_name,
			"disabled": row.disabled,
			"stock": row.is_stock_item,
			"template": row.has_variants,
			"recipe": int(bool(row.is_stock_item or row.has_variants or row.name in bundles or row.name in combos)),
		}
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", codes]},
			fields=["name", "item_name", "disabled", "is_stock_item", "has_variants"],
		)
	}


@frappe.whitelist()
def get_recipe(item_code):
	"""The materials an item takes out of stock, with the stock unit of each."""
	require_feature("product_editor")
	bundle = frappe.db.get_value("Product Bundle", {"new_item_code": item_code}, "name")
	if not bundle:
		return []
	rows = frappe.get_all(
		"Product Bundle Item",
		filters={"parent": bundle, "parenttype": "Product Bundle"},
		fields=["item_code", "qty", "uom", "description", "show_in_pos", "custom_is_fixed"],
		order_by="idx",
	)
	items = {
		i.name: i
		for i in frappe.get_all(
			"Item",
			filters={"name": ["in", [r.item_code for r in rows] or [""]]},
			fields=["name", "item_name", "stock_uom", "disabled", "is_stock_item"],
		)
	}
	for row in rows:
		item = items.get(row.item_code) or {}
		row.item_name = item.get("item_name") or row.description or row.item_code
		row.stock_uom = item.get("stock_uom")
		row.disabled = item.get("disabled", 1)
		row.is_stock_item = item.get("is_stock_item", 0)
	return rows


@frappe.whitelist()
def check_item(item):
	"""What is wrong with an item before it is saved: {errors, warnings}. An error stops the save."""
	require_feature("product_editor")
	item = frappe._dict(json.loads(item) if isinstance(item, str) else item)
	errors, warnings = [], []
	new = cint(item.is_new)

	if new and frappe.db.exists("Item", item.item_code):
		errors.append(_("Item code {0} already exists.").format(item.item_code))
	same_name = frappe.db.get_value(
		"Item", {"item_name": item.item_name, "name": ["!=", item.item_code], "disabled": 0}, "name"
	)
	if same_name:
		warnings.append(_("Item {0} already has the same name.").format(same_name))

	if not cint(item.has_variants) and not cint(item.is_stock_item):
		prices = {p.get("price_list"): flt(p.get("price")) for p in item.prices or []}
		if not prices:
			warnings.append(_("The item has no selling price."))
		for price_list, price in prices.items():
			if price == 0:
				warnings.append(_("The price on {0} is zero.").format(price_list))

	if item.product_type == "combo":
		if cint(item.is_stock_item):
			errors.append(_("A stock item cannot be a combo."))
		_check_sections(item.sections or [], errors, warnings)
		if not cint(item.ask_choices) and _leaves_a_choice(item.sections or []):
			warnings.append(
				_("The choice screen is off but a section has nothing fixed or default: the POS will refuse the order.")
			)
	elif not cint(item.has_variants) and not cint(item.is_stock_item):
		recipe = get_recipe(item.recipe_from or item.item_code)
		if not recipe:
			warnings.append(_("The item has no recipe: selling it takes nothing out of stock."))
		for row in recipe:
			if row.disabled or not row.is_stock_item:
				warnings.append(_("Recipe: {0} is disabled or is not a stock item.").format(row.item_name))
			elif row.uom and row.stock_uom and row.uom != row.stock_uom:
				warnings.append(
					_("Recipe: {0} is written in {1} and stocked in {2}.").format(row.item_name, row.uom, row.stock_uom)
				)

	packaging = _items_state(item.packaging or [])
	for code in dict.fromkeys(item.packaging or []):
		if code not in packaging or packaging[code]["disabled"]:
			errors.append(_("Packaging: {0} is disabled or does not exist.").format(code))
	return {"errors": errors, "warnings": warnings}


def _active(section):
	return [] if cint(section.get("paused")) else [o for o in section.get("items") or [] if not cint(o.get("paused"))]


def _leaves_a_choice(sections):
	return any(
		_active(s) and not any(cint(o.get("is_fixed")) or cint(o.get("default_selected")) for o in _active(s))
		for s in sections
	)


def _check_sections(sections, errors, warnings):
	if not sections:
		errors.append(_("The combo has no sections."))
	elif not any(_active(s) for s in sections):
		errors.append(_("Every section of the combo is paused."))
	state = _items_state([o.get("item_code") for s in sections for o in s.get("items") or []])
	names = Counter((s.get("name") or "").strip() for s in sections)
	for section in sections:
		name = (section.get("name") or "").strip()
		if not name:
			errors.append(_("A combo section has no name."))
			continue
		if names[name] > 1:
			errors.append(_("Section {0} is repeated.").format(name))
			names[name] = 1
		if not section.get("items"):
			errors.append(_("Section {0} has no items.").format(name))
		if cint(section.get("min_qty")) > cint(section.get("max_qty")):
			errors.append(_("Section {0}: the minimum is more than the maximum.").format(name))
		for option in section.get("items") or []:
			info = state.get(option.get("item_code"))
			if not info:
				errors.append(_("Section {0}: item {1} does not exist.").format(name, option.get("item_code")))
		for option in _active(section):
			info = state.get(option.get("item_code"))
			if info and info["disabled"]:
				warnings.append(_("Section {0}: {1} is a disabled item, the POS will not offer it.").format(name, info["item_name"]))
			elif info and not info["recipe"]:
				warnings.append(_("Section {0}: {1} has no recipe.").format(name, info["item_name"]))
