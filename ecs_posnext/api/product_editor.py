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
from ecs_posnext.api.stock_units import stock_factor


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
def get_default_uom():
	"""The stock unit a new item opens with: what the Item form uses, when that unit is enabled."""
	require_feature("product_editor")
	for uom in (
		frappe.get_meta("Item").get_field("stock_uom").default,
		frappe.db.get_single_value("Stock Settings", "stock_uom"),
	):
		if uom and frappe.db.get_value("UOM", uom, "enabled"):
			return uom
	return ""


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
			"item_code": row.name,
			"item_name": row.item_name,
			"english": row.get("custom_item_name_english"),
			"uom": row.stock_uom,
			"disabled": row.disabled,
			"stock": row.is_stock_item,
			"template": row.has_variants,
			"recipe": int(bool(row.is_stock_item or row.has_variants or row.name in bundles or row.name in combos)),
		}
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", codes]},
			fields=["name", "item_name", "stock_uom", "disabled", "is_stock_item", "has_variants", *_english()],
		)
	}


def _english():
	return ["custom_item_name_english"] if frappe.get_meta("Item").has_field("custom_item_name_english") else []


_SAME_LETTER = str.maketrans("أإآىة", "ااايه", "ـًٌٍَُِّْ")


def _plain(text):
	"""Lower case, and one form for the Arabic letters people write in different ways."""
	return (text or "").lower().translate(_SAME_LETTER)


@frappe.whitelist()
def search_items(txt="", kind="all", start=0, page_length=30):
	"""Items for the item window of the editor. Every word must be in the code or one of the two names.
	`kind`: stock, sale (not a stock item), combo or all."""
	require_feature("product_editor")
	filters = {"disabled": 0}
	if kind in ("stock", "sale"):
		filters["is_stock_item"] = int(kind == "stock")
	elif kind == "combo":
		filters["name"] = ["in", _combos() or [""]]
	rows = frappe.get_all(
		"Item",
		filters=filters,
		fields=["name", "item_name", "item_group", "stock_uom", "is_stock_item", "has_variants", "variant_of", *_english()],
		order_by="item_name asc, name asc",
	)
	words = _plain(txt).split()
	found = []
	for row in rows:
		text = _plain(f"{row.name} {row.item_name} {row.get('custom_item_name_english') or ''}")
		if all(word in text for word in words):
			found.append(row)
	start, page_length = cint(start), min(cint(page_length) or 30, 100)
	page = found[start : start + page_length]
	state = _items_state([row.name for row in page])
	return {
		"total": len(found),
		"items": [
			{**state[row.name], "item_group": row.item_group, "variant_of": row.variant_of} for row in page if row.name in state
		],
	}


def _combos():
	return frappe.get_all("Combo Component", filters={"parenttype": "Item"}, pluck="parent", distinct=True)


@frappe.whitelist()
def get_copy_source(item_code):
	"""What another item can lend to the one being edited: recipe, packaging and combo sections."""
	require_feature("product_editor")
	item = frappe.get_doc("Item", item_code)
	packaging = lambda field: [{"item_code": r.item_code, "qty": r.qty, "uom": r.uom} for r in item.get(field) or []]
	return {
		"item_code": item.name,
		"item_name": item.item_name,
		"recipe": get_recipe(item_code),
		"takeaway": packaging("packaging_takeaway") or packaging("packaging_delivery"),
		"dinein": packaging("packaging_dinein"),
		"combo_components": [r.as_dict() for r in item.get("combo_components") or []],
	}


@frappe.whitelist()
def get_item_groups():
	"""The groups an item can be in, with the Arabic and English name of each when the site has them."""
	require_feature("product_editor")
	meta = frappe.get_meta("Item Group")
	names = {k: f for k, f in (("ar", "custom_item_group_arabic"), ("en", "custom_item_group_english")) if meta.has_field(f)}
	return [
		{"name": g.name, "is_group": g.is_group, **{k: g.get(f) or g.name for k, f in names.items()}}
		for g in frappe.get_all("Item Group", fields=["name", "is_group", *names.values()], order_by="lft asc")
	]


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
			fields=["name", "item_name", "stock_uom", "disabled", "is_stock_item", *_english()],
		)
	}
	for row in rows:
		item = items.get(row.item_code) or {}
		row.item_name = item.get("item_name") or row.description or row.item_code
		row.english = item.get("custom_item_name_english")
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
	english = frappe.get_meta("Item").get_field("custom_item_name_english")
	if english and not ((item.fields or {}).get("custom_item_name_english") or "").strip():
		needed = new and (english.reqd or english.mandatory_depends_on)
		(errors if needed else warnings).append(_("Write the English name of the item."))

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
		recipe = _sent_recipe(item.recipe) if item.recipe is not None else get_recipe(item.recipe_from or item.item_code)
		if not recipe and not new and get_recipe(item.item_code):
			errors.append(_("The recipe must keep at least one material."))
		elif not recipe:
			warnings.append(_("The item has no recipe: selling it takes nothing out of stock."))
		for row in recipe:
			if row.disabled or not row.is_stock_item:
				warnings.append(_("Recipe: {0} is disabled or is not a stock item.").format(row.item_name))
			elif row.uom and row.stock_uom and row.uom != row.stock_uom:
				# Show what the sale takes. A unit without a conversion is taken as the stock unit
				out = flt(flt(row.qty) * stock_factor(row.item_code, row.uom), 6)
				warnings.append(
					_("Recipe: {0} is written in {1}, but {2} is what leaves the stock.").format(
						row.item_name, row.uom, f"{out:g} {row.stock_uom}"
					)
				)
			if flt(row.qty) <= 0:
				errors.append(_("Recipe: write the quantity of {0}.").format(row.item_name))
		for name in _repeated(row.item_name for row in recipe):
			warnings.append(_("Recipe: {0} is written twice.").format(name))

	lists = item.packaging or {}
	if isinstance(lists, list):
		lists = {"": [{"item_code": code, "qty": 1} for code in lists]}
	packaging = _items_state([r.get("item_code") for rows in lists.values() for r in rows])
	for rows in lists.values():
		for row in rows:
			info = packaging.get(row.get("item_code"))
			if not info or info["disabled"]:
				errors.append(_("Packaging: {0} is disabled or does not exist.").format(row.get("item_code")))
			elif flt(row.get("qty")) <= 0:
				errors.append(_("Packaging: write the quantity of {0}.").format(info["item_name"]))
		for code in _repeated(r.get("item_code") for r in rows):
			warnings.append(_("Packaging: {0} is written twice.").format((packaging.get(code) or {}).get("item_name") or code))
	addons = _items_state([a.get("item_code") for a in item.addons or []])
	for addon in item.addons or []:
		info = addons.get(addon.get("item_code"))
		if not info or info["disabled"]:
			errors.append(_("Add-on: {0} is disabled or does not exist.").format(addon.get("item_code")))
	return {"errors": list(dict.fromkeys(errors)), "warnings": list(dict.fromkeys(warnings))}


def _repeated(values):
	return [value for value, count in Counter(values).items() if count > 1]


def _sent_recipe(rows):
	"""The recipe as it is on the screen, with what the server knows about each material."""
	state = _items_state([r.get("item_code") for r in rows])
	return [
		frappe._dict(
			r,
			item_name=(state.get(r.get("item_code")) or {}).get("item_name") or r.get("item_code"),
			stock_uom=(state.get(r.get("item_code")) or {}).get("uom"),
			disabled=(state.get(r.get("item_code")) or {"disabled": 1})["disabled"],
			is_stock_item=(state.get(r.get("item_code")) or {}).get("stock"),
		)
		for r in rows
	]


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
		for code in _repeated(o.get("item_code") for o in section.get("items") or []):
			warnings.append(_("Section {0}: {1} is written twice.").format(name, (state.get(code) or {}).get("item_name") or code))
		if any(flt(o.get("extra_price")) < 0 or flt(o.get("qty") or 1) <= 0 for o in section.get("items") or []):
			errors.append(_("Section {0}: a quantity or an extra price is not right.").format(name))
		if section.get("items") and not cint(section.get("paused")) and not _active(section):
			warnings.append(_("Section {0}: every option is paused, the cashier does not see the section.").format(name))
		if sum(cint(o.get("default_selected")) and not cint(o.get("is_fixed")) for o in _active(section)) > max(cint(section.get("max_qty")), 1):
			warnings.append(_("Section {0}: more options are chosen by default than the cashier can choose.").format(name))
		for option in _active(section):
			info = state.get(option.get("item_code"))
			if info and info["disabled"]:
				warnings.append(_("Section {0}: {1} is a disabled item, the POS will not offer it.").format(name, info["item_name"]))
			elif info and not info["recipe"]:
				warnings.append(_("Section {0}: {1} has no recipe.").format(name, info["item_name"]))


# Saving

# What the editor may write on an Item. Stock settings are written only when the item is created.
_FIELDS = (
	"item_name", "custom_item_name_arabic", "custom_item_name_english", "item_group", "custom_item_classification",
	"kds_station", "image", "custom_fast_sell", "disabled", "packaging_delivery", "packaging_dinein",
	"packaging_takeaway", "custom_addons", "custom_addons_label", "enabled_item_bundle", "combo_components",
)  # fmt: skip


@frappe.whitelist(methods=["POST"])
def save_item(item):
	"""Saves an item with its prices and recipe together: all of it is saved, or none of it."""
	require_feature("product_editor")
	item = frappe._dict(json.loads(item) if isinstance(item, str) else item)
	wrong = check_item(item)["errors"]
	if wrong:
		frappe.throw("<br>".join(wrong), title=_("Product Editor"))

	fields = {k: v for k, v in (item.fields or {}).items() if k in _FIELDS}
	if cint(item.is_new):
		doc = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item.item_code,
				"include_item_in_manufacturing": 0,
				"is_stock_item": cint(item.is_stock_item),
				"stock_uom": item.stock_uom or "Unit",
				**fields,
			}
		)
		doc.insert()
	else:
		doc = frappe.get_doc("Item", item.item_code, for_update=True)
		if str(doc.modified) != str(item.modified):
			frappe.throw(_("Someone else changed this item. Open it again before you save."))
		doc.update(fields)
		doc.save()

	_save_prices(doc.name, item.prices or [], item.removed_prices or [])
	if item.recipe_changed and item.recipe:
		from ecs_posnext.api.item_manager import upsert_product_bundle

		upsert_product_bundle(doc.name, item.recipe)
	return {"item_code": doc.name}


def _save_prices(item_code, prices, removed):
	for name in removed:
		if frappe.db.get_value("Item Price", name, "item_code") == item_code:
			frappe.delete_doc("Item Price", name)
	for row in prices:
		if row.get("name"):
			doc = frappe.get_doc("Item Price", row["name"])
			if doc.item_code != item_code:
				frappe.throw(_("The price of another item was sent."))
			if flt(doc.price_list_rate) == flt(row.get("price")):
				continue
			doc.price_list_rate = flt(row.get("price"))
			doc.save()
		else:
			frappe.get_doc(
				doctype="Item Price", item_code=item_code, price_list=row.get("price_list"),
				price_list_rate=flt(row.get("price")), selling=1,
			).insert()  # fmt: skip
