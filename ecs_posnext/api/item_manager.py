"""Items, variants, prices and packaging for the Product Editor page. Mumo Item Request and Mumo
Recipe (Client Scripts) call the variants, bundle and price methods too."""

import json
import frappe
from frappe import _
from frappe.utils import flt
from ecs_posnext.api.feature_access import require_feature


# =============================================================================
# READ helpers
# =============================================================================

@frappe.whitelist()
def get_item_attributes():
	"""Return all Item Attributes with their values in 2 queries (no N+1)."""
	attributes = frappe.get_all(
		"Item Attribute",
		fields=["name", "attribute_name"],
		order_by="attribute_name asc",
		limit_page_length=0,
	)
	if not attributes:
		return attributes

	attr_names = [a["name"] for a in attributes]
	all_values = frappe.get_all(
		"Item Attribute Value",
		filters=[["parent", "in", attr_names]],
		fields=["parent", "attribute_value", "abbr"],
		order_by="parent asc, idx asc",
		limit_page_length=0,
	)
	values_map = {}
	for v in all_values:
		values_map.setdefault(v["parent"], []).append(v)

	for attr in attributes:
		attr["values"] = values_map.get(attr["name"], [])

	return attributes


# =============================================================================
# WRITE bulk helpers
# =============================================================================

@frappe.whitelist()
def bulk_create_variants(template_code, variants, template_name="", template_name_arabic="", item_group=""):
	"""
	Enqueue creation of variant Items in a background job.
	Returns immediately with {queued: true}.
	Sends realtime event 'variants_save_done' to the requesting user when complete.

	Each entry in `variants` may carry a `prices` list of {price_list, price} —
	that variant's own rates. There is no template-level price list.
	"""
	require_feature("product_editor")
	if isinstance(variants, str):
		variants = json.loads(variants)

	user = frappe.session.user
	frappe.enqueue(
		"ecs_posnext.api.item_manager._do_create_variants_job",
		queue="long",
		timeout=600,
		user=user,
		template_code=template_code,
		variants=variants,
		template_name=template_name,
		template_name_arabic=template_name_arabic,
		item_group=item_group,
	)
	return {"queued": True}


def _do_create_variants_job(user, template_code, variants, template_name="", template_name_arabic="", item_group=""):
	"""
	Background worker: create variant Items + upsert prices, then notify frontend.
	"""
	try:
		# --- 1. Create new variant Items ---
		requested_codes = [v["item_code"] for v in variants if v.get("item_code")]
		# Codes that already exist in the DB *before* this batch — genuine
		# re-saves that we skip.
		db_existing = set()
		if requested_codes:
			rows = frappe.get_all(
				"Item",
				filters=[["item_code", "in", requested_codes]],
				fields=["item_code", "variant_of"],
				limit_page_length=0,
			)
			for r in rows:
				db_existing.add(r["item_code"])

		created = []
		skipped = []
		used = set()  # codes already consumed within this batch
		seen_attr_sigs = set()  # attribute combinations already handled this batch

		def _attr_sig(attr_list):
			# A stable signature for an attribute combination. ERPNext forbids
			# two variants of one template having the same attribute values.
			return tuple(sorted(
				(str(a.get("attribute")), str(a.get("value"))) for a in attr_list
			))

		for v in variants:
			code = (v.get("item_code") or "").strip()
			if not code:
				continue

			attrs = v.get("attributes") or []
			# Skip combinations that repeat within this batch — they would be
			# rejected by ERPNext as duplicate variants anyway.
			sig = _attr_sig(attrs)
			if sig in seen_attr_sigs:
				skipped.append(code)
				continue
			seen_attr_sigs.add(sig)

			# Already in the DB by code → genuine duplicate variant, skip it.
			if code in db_existing:
				skipped.append(code)
				continue
			# Disambiguate code collisions *within this batch*. Arabic attribute
			# values often truncate to the same client-generated code, which
			# previously caused all-but-one of them to be silently dropped.
			# Append a numeric suffix so every distinct variant is created.
			base_code = code
			suffix = 1
			while code in used or code in db_existing:
				code = f"{base_code}-{suffix}"
				suffix += 1
			used.add(code)

			v_name = v.get("name", code)
			doc = frappe.get_doc({
				"doctype": "Item",
				"item_code": code,
				"item_name": f"{template_name} - {v_name}" if template_name else code,
				"custom_item_name_arabic": f"{template_name_arabic} - {v_name}" if template_name_arabic else "",
				"item_group": item_group,
				"variant_of": template_code,
				"standard_rate": flt(v.get("price", 0)),
				"is_stock_item": 0,
				"stock_uom": "Unit",
				"attributes": [
					{"attribute": a["attribute"], "attribute_value": a["value"]}
					for a in attrs
				],
			})
			# A variant with this attribute combination may already exist in the
			# DB under a different code (ItemVariantExistsError), or be otherwise
			# invalid. Isolate each insert with a savepoint so a single failure
			# skips just that variant instead of aborting the whole batch.
			frappe.db.savepoint("variant_insert")
			try:
				doc.insert(ignore_permissions=True)
			except frappe.ValidationError:
				frappe.db.rollback(save_point="variant_insert")
				used.discard(code)
				skipped.append(code)
				continue
			created.append({"original": v["item_code"], "created": code})

		frappe.db.commit()

		# --- 2. Upsert Item Prices for newly created variants ---
		# Each variant carries its OWN per-price-list rates (set in the editor's
		# per-variant prices dialog). A variant is only priced on the lists it
		# was actually given — no list is filled in by default.
		if created:
			code_map = {c["original"]: c["created"] for c in created}
			created_originals = {c["original"] for c in created}
			price_entries = []
			for v in variants:
				if v["item_code"] not in created_originals:
					continue
				final_code = code_map[v["item_code"]]
				for p in (v.get("prices") or []):
					if not p.get("price_list"):
						continue
					price_entries.append({
						"item_code": final_code,
						"price_list": p["price_list"],
						"price": flt(p.get("price") or 0),
					})

			if price_entries:
				item_codes = list({e["item_code"] for e in price_entries})
				existing_prices = frappe.get_all(
					"Item Price",
					filters=[["item_code", "in", item_codes], ["selling", "=", 1]],
					fields=["name", "item_code", "price_list", "price_list_rate"],
					limit_page_length=0,
				)
				ep_map = {(r["item_code"], r["price_list"]): r for r in existing_prices}
				now_dt = frappe.utils.now()
				for entry in price_entries:
					key = (entry["item_code"], entry["price_list"])
					if key in ep_map:
						frappe.db.sql(
							"UPDATE `tabItem Price` SET price_list_rate=%s, modified=%s WHERE name=%s",
							(entry["price"], now_dt, ep_map[key]["name"]),
						)
					else:
						ip = frappe.get_doc({
							"doctype": "Item Price",
							"item_code": entry["item_code"],
							"price_list": entry["price_list"],
							"price_list_rate": entry["price"],
							"selling": 1,
						})
						ip.insert(ignore_permissions=True)
				frappe.db.commit()

		frappe.publish_realtime(
			event="variants_save_done",
			message={"success": True, "created": len(created), "skipped": len(skipped), "template_code": template_code},
			user=user,
			after_commit=True,
		)

	except Exception as e:
		frappe.log_error(frappe.get_traceback(), "bulk_create_variants job failed")
		frappe.publish_realtime(
			event="variants_save_done",
			message={"success": False, "error": str(e), "template_code": template_code},
			user=user,
			after_commit=True,
		)


@frappe.whitelist()
def bulk_update_variant_rates(variants):
	"""
	Bulk-update standard_rate for existing variant Items.
	variants: JSON list of {item_code, price}
	Returns {updated: N}
	"""
	require_feature("product_editor")
	if isinstance(variants, str):
		variants = json.loads(variants)
	if not variants:
		return {"updated": 0}

	user = frappe.session.user
	now = frappe.utils.now()
	for v in variants:
		disabled = 1 if v.get("disabled") else 0
		frappe.db.sql(
			"UPDATE `tabItem` SET standard_rate=%s, disabled=%s, modified=%s, modified_by=%s WHERE name=%s",
			(float(v["price"]), disabled, now, user, v["item_code"]),
		)

	frappe.db.commit()
	return {"updated": len(variants)}


@frappe.whitelist()
def bulk_upsert_item_prices(entries):
	"""
	Bulk upsert Item Price records.
	entries: JSON list of {item_code, price_list, price}
	Loads all existing prices in ONE query, then updates/inserts with minimal round trips.
	Returns {updated: N, inserted: N}
	"""
	require_feature("product_editor")
	if isinstance(entries, str):
		entries = json.loads(entries)
	if not entries:
		return {"updated": 0, "inserted": 0}

	item_codes = list({e["item_code"] for e in entries})
	# Load ALL existing prices for these items (any selling/buying flag) so we
	# update instead of inserting a duplicate.
	existing = frappe.get_all(
		"Item Price",
		filters=[["item_code", "in", item_codes]],
		fields=["name", "item_code", "price_list", "price_list_rate", "selling"],
		limit_page_length=0,
	)
	existing_map = {}
	for r in existing:
		key = (r["item_code"], r["price_list"])
		# Prefer a selling price for the key when one exists.
		if key not in existing_map or r.get("selling"):
			existing_map[key] = r

	user = frappe.session.user
	now = frappe.utils.now()

	def _update_rate(name, price):
		frappe.db.sql(
			"UPDATE `tabItem Price` SET price_list_rate=%s, selling=1, modified=%s, modified_by=%s WHERE name=%s",
			(price, now, user, name),
		)

	updated = 0
	inserted = 0
	for entry in entries:
		key = (entry["item_code"], entry["price_list"])
		price = float(entry.get("price") or 0)
		rec = existing_map.get(key)
		if rec:
			if float(rec.get("price_list_rate") or 0) != price:
				_update_rate(rec["name"], price)
				updated += 1
			continue

		# Insert, guarding against ERPNext's duplicate-price validation.
		frappe.db.savepoint("ip_insert")
		try:
			doc = frappe.get_doc({
				"doctype": "Item Price",
				"item_code": entry["item_code"],
				"price_list": entry["price_list"],
				"price_list_rate": price,
				"selling": 1,
			})
			doc.insert(ignore_permissions=True)
			existing_map[key] = {"name": doc.name, "price_list_rate": price}
			inserted += 1
		except Exception:
			frappe.db.rollback(save_point="ip_insert")
			dup = frappe.get_all(
				"Item Price",
				filters={"item_code": entry["item_code"], "price_list": entry["price_list"]},
				fields=["name"],
				limit_page_length=1,
			)
			if dup:
				_update_rate(dup[0]["name"], price)
				existing_map[key] = {"name": dup[0]["name"], "price_list_rate": price}
				updated += 1

	frappe.db.commit()
	return {"updated": updated, "inserted": inserted}


@frappe.whitelist()
def get_editor_variants(template_item):
	"""Return all variants for a template item with ALL price list prices — for the product editor."""
	if not frappe.db.exists("Item", template_item):
		frappe.throw(_("Item {0} not found").format(template_item))

	variants = frappe.db.sql("""
		SELECT
			i.name AS item_code,
			i.item_name,
			i.standard_rate,
			i.enabled_item_bundle,
			i.disabled
		FROM `tabItem` i
		WHERE i.variant_of = %(template)s
		ORDER BY i.name ASC
	""", {"template": template_item}, as_dict=True)

	if not variants:
		return {"variants": [], "attributes": []}

	variant_codes = [v.item_code for v in variants]

	# All attributes for all variants in one query
	attrs = frappe.get_all(
		"Item Variant Attribute",
		filters={"parent": ["in", variant_codes]},
		fields=["parent", "attribute", "attribute_value"],
		order_by="parent asc, idx asc",
	)
	attr_map = {}
	for a in attrs:
		attr_map.setdefault(a.parent, {})[a.attribute] = a.attribute_value

	# All selling prices for all variants in one query
	prices = frappe.get_all(
		"Item Price",
		filters={"item_code": ["in", variant_codes], "selling": 1},
		fields=["item_code", "name", "price_list", "price_list_rate"],
		order_by="item_code asc, price_list asc",
	)
	price_map = {}
	for p in prices:
		price_map.setdefault(p.item_code, []).append({
			"name": p.name,
			"price_list": p.price_list,
			"price": p.price_list_rate,
		})

	# Build attribute summary for the editor (unique values per attribute)
	attr_summary = {}
	for v in variants:
		for attr, val in attr_map.get(v.item_code, {}).items():
			attr_summary.setdefault(attr, [])
			if val not in attr_summary[attr]:
				attr_summary[attr].append(val)

	packaging_map = _get_packaging_map(variant_codes)

	result_variants = []
	for v in variants:
		result_variants.append({
			# The variant's OWN packaging. Empty lists mean it has none and the POS
			# uses the template's packaging (invoices._get_item_packaging).
			"packaging": packaging_map.get(v.item_code, {"dinein": [], "takeaway": []}),
			"item_code": v.item_code,
			"item_name": v.item_name,
			"standard_rate": v.standard_rate or 0,
			# Every price list this variant is priced on. This is the only source
			# of truth for variant pricing — there is no single "display price",
			# because collapsing the lists to one number is what silently
			# overwrote per-list rates on save.
			"prices": price_map.get(v.item_code, []),
			"attributes": attr_map.get(v.item_code, {}),
			"enabled_item_bundle": v.enabled_item_bundle,
			"disabled": v.disabled,
		})

	attributes = [{"attribute": attr, "values": vals} for attr, vals in attr_summary.items()]

	return {"variants": result_variants, "attributes": attributes}


# =============================================================================
# Variant packaging
# =============================================================================
# A variant either has its OWN packaging rows, or none — then the POS issues the
# template's packaging (invoices._get_item_packaging). Sizes often need different
# containers (e.g. Medium vs Large), so template packaging is never copied onto
# variants automatically: the editor shows each variant's state and the user decides.

def _get_packaging_map(item_codes):
	"""{item_code: {"dinein": [...], "takeaway": [...]}} for items that have rows.

	Takeaway / Delivery / Talabat are one list in the editor (saved to both
	packaging_takeaway and packaging_delivery); packaging_delivery is only read when
	an item has no takeaway rows (items saved before the two were merged)."""
	if not item_codes:
		return {}
	rows = frappe.get_all(
		"POS Packaging Item",
		filters={"parenttype": "Item", "parent": ["in", list(item_codes)]},
		fields=["parent", "parentfield", "item_code", "qty", "uom"],
		order_by="parent asc, parentfield asc, idx asc",
	)
	raw = {}
	for r in rows:
		raw.setdefault(r.parent, {}).setdefault(r.parentfield, []).append(
			{"item_code": r.item_code, "qty": flt(r.qty) or 1, "uom": r.uom or None}
		)
	out = {}
	for code, fields in raw.items():
		out[code] = {
			"dinein": fields.get("packaging_dinein", []),
			"takeaway": fields.get("packaging_takeaway") or fields.get("packaging_delivery", []),
		}
	return out


def _clean_packaging_rows(rows):
	return [
		# uom is kept as-is: the POS converts qty with it (invoices._append_packaging_items).
		{"item_code": r.get("item_code"), "qty": flt(r.get("qty")) or 1, "uom": r.get("uom") or None}
		for r in (rows or [])
		if r.get("item_code")
	]


@frappe.whitelist()
def save_variant_packaging(template_item, variants):
	"""Save the packaging of several variants of one template.

	variants: [{item_code, follow_template, dinein: [{item_code, qty}], takeaway: [...]}]
	  * follow_template = 1 → the variant's own rows are removed, so the POS uses the
	    template's packaging for it.
	  * otherwise the variant gets exactly the given rows (takeaway is also written
	    to packaging_delivery, which Talabat reads).
	Only variants whose packaging actually changes are saved.
	"""
	require_feature("product_editor")
	if isinstance(variants, str):
		variants = json.loads(variants)
	frappe.has_permission("Item", "write", throw=True)

	codes = [v.get("item_code") for v in variants or [] if v.get("item_code")]
	belongs = set(
		frappe.get_all("Item", filters={"name": ["in", codes], "variant_of": template_item}, pluck="name")
	) if codes else set()

	current = _get_packaging_map(codes)
	updated, unchanged = [], []
	for v in variants or []:
		code = v.get("item_code")
		if not code:
			continue
		if code not in belongs:
			frappe.throw(_("{0} is not a variant of {1}").format(code, template_item))

		if frappe.utils.cint(v.get("follow_template")):
			dinein, takeaway = [], []
		else:
			dinein = _clean_packaging_rows(v.get("dinein"))
			takeaway = _clean_packaging_rows(v.get("takeaway"))

		have = current.get(code, {"dinein": [], "takeaway": []})
		if have["dinein"] == dinein and have["takeaway"] == takeaway:
			unchanged.append(code)
			continue

		doc = frappe.get_doc("Item", code)
		doc.set("packaging_dinein", dinein)
		doc.set("packaging_takeaway", takeaway)
		doc.set("packaging_delivery", [dict(r) for r in takeaway])
		doc.save()
		updated.append(code)

	return {"updated": updated, "unchanged": unchanged}


@frappe.whitelist()
def get_item_manager_items(search_term="", start=0, page_length=20, item_group=None, item_classification=None,
		item_type=None, price_list=None, show_disabled=0):
	"""One page of items for the Product Editor, with the price on `price_list` and how many items
	of each type match the other filters."""
	require_feature("product_editor")
	start = frappe.utils.cint(start)
	page_length = frappe.utils.cint(page_length) or 20

	has_arabic = _has_field("Item", "custom_item_name_arabic")
	has_classification = _has_field("Item", "custom_item_classification")
	has_bundle = _has_field("Item", "enabled_item_bundle")
	has_fast_sell = _has_field("Item", "custom_fast_sell")

	extra_fields = ", is_stock_item"
	if _has_field("Item", "custom_item_name_english"):
		extra_fields += ", custom_item_name_english"
	if has_arabic:
		extra_fields += ", custom_item_name_arabic"
	if has_classification:
		extra_fields += ", custom_item_classification"
	if has_bundle:
		extra_fields += ", enabled_item_bundle"
	if has_fast_sell:
		extra_fields += ", custom_fast_sell"

	conditions = [] if frappe.utils.cint(show_disabled) else ["disabled = 0"]
	params = {}

	if item_group:
		conditions.append("item_group = %(item_group)s")
		params["item_group"] = item_group

	if item_classification and has_classification:
		conditions.append("custom_item_classification = %(item_classification)s")
		params["item_classification"] = item_classification

	bundle = "IFNULL(enabled_item_bundle, 0)" if has_bundle else "0"
	types = {
		"template": "has_variants = 1",
		"variant": "IFNULL(variant_of, '') != ''",
		"bundle": f"{bundle} = 1",
		"normal": f"has_variants = 0 AND IFNULL(variant_of, '') = '' AND {bundle} = 0",
		"stock": "is_stock_item = 1",
	}

	if search_term:
		names = [f for f in ("item_code", "item_name", "custom_item_name_arabic", "custom_item_name_english") if _has_field("Item", f)]
		conditions.append("(" + " OR ".join(f"{f} LIKE %(search)s" for f in names) + ")")
		params["search"] = f"%{search_term}%"

	where_clause = " AND ".join(conditions) or "1 = 1"
	counts = frappe.db.sql(
		"SELECT COUNT(*) AS `all`, "
		+ ", ".join(f"IFNULL(SUM({condition}), 0) AS `{key}`" for key, condition in types.items())
		+ f" FROM `tabItem` WHERE {where_clause}",
		params,
		as_dict=True,
	)[0]
	if item_type in types:
		where_clause += f" AND ({types[item_type]})"

	items = frappe.db.sql(f"""
		SELECT
			name, item_code, item_name, item_group,
			has_variants, variant_of, standard_rate,
			image, disabled, modified
			{extra_fields}
		FROM `tabItem`
		WHERE {where_clause}
		ORDER BY modified DESC, name ASC
		LIMIT %(limit)s OFFSET %(offset)s
	""", {**params, "limit": page_length, "offset": start}, as_dict=1)

	total = frappe.db.sql(
		f"SELECT COUNT(*) FROM `tabItem` WHERE {where_clause}", params
	)[0][0]

	price_list = price_list or _default_price_list()
	if price_list and items:
		prices = {
			p.item_code: p.price_list_rate
			for p in frappe.get_all(
				"Item Price",
				filters={"item_code": ["in", [i.name for i in items]], "price_list": price_list, "selling": 1},
				fields=["item_code", "price_list_rate"],
				order_by="valid_from asc",
			)
		}
		for item in items:
			item.price = prices.get(item.name)

	return {"items": items, "total": total, "counts": counts, "price_list": price_list}


@frappe.whitelist()
def get_product_bundle(item_code):
	"""Return Product Bundle rows for an item."""
	bundle_name = frappe.db.get_value("Product Bundle", {"new_item_code": item_code}, "name")
	if not bundle_name:
		return {"exists": False, "items": []}

	bundle = frappe.get_doc("Product Bundle", bundle_name)
	return {
		"exists": True,
		"name": bundle.name,
		"items": [
			{
				"item_code": row.item_code,
				"item_name": frappe.db.get_value("Item", row.item_code, "item_name") or row.description or row.item_code,
				"qty": row.qty,
				"uom": getattr(row, "uom", None),
				"description": row.description,
			}
			for row in bundle.items
		],
	}


# =============================================================================
# CREATE helpers
# =============================================================================

# =============================================================================
# Private helpers
# =============================================================================

def _default_price_list():
	"""The price list the user sells on: his shift's or his own POS Profile, else the system's."""
	user = frappe.session.user
	profile = frappe.db.get_value(
		"POS Opening Shift", {"user": user, "status": "Open", "docstatus": 1}, "pos_profile"
	) or frappe.db.get_value("POS Profile User", {"user": user, "parenttype": "POS Profile"}, "parent")
	return (
		(profile and frappe.db.get_value("POS Profile", profile, "selling_price_list"))
		or frappe.db.get_single_value("Selling Settings", "selling_price_list")
		or frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
	)


def _has_field(doctype, fieldname):
	return bool(frappe.get_meta(doctype).has_field(fieldname))


@frappe.whitelist()
def upsert_product_bundle(new_item_code, items):
	"""Create or UPDATE-IN-PLACE the Product Bundle for an item.

	The POS ingredient editor used to delete + recreate the bundle, which fails once
	the bundle has been used on a submitted Sales Invoice (ERPNext blocks deleting a
	linked Product Bundle). Updating the existing bundle's items in place avoids the
	delete entirely, so editing ingredients works even for items that have already sold.
	"""
	require_feature("product_editor")
	items = json.loads(items) if isinstance(items, str) else (items or [])
	existing = frappe.db.get_value("Product Bundle", {"new_item_code": new_item_code}, "name")
	doc = frappe.get_doc("Product Bundle", existing) if existing else None
	# A line carries settings no editor sends (default item, set number, hidden…): the line of
	# the same material keeps them instead of being rebuilt from the few fields sent here.
	kept = {}
	for row in doc.items if doc else []:
		values = {f.fieldname: row.get(f.fieldname) for f in row.meta.fields if f.fieldtype not in frappe.model.no_value_fields}
		kept.setdefault(row.item_code, []).append(values)

	def _kept(item_code):
		return kept[item_code].pop(0) if kept.get(item_code) else {}

	rows = [
		{
			**_kept(it.get("item_code")),
			"item_code": it.get("item_code"),
			"qty": flt(it.get("qty")) or 1,
			"uom": it.get("uom") or None,
			"description": it.get("description") or it.get("item_name") or it.get("item_code"),
			**{field: 1 if it.get(field) else 0 for field in ("show_in_pos", "custom_is_fixed") if field in it},
		}
		for it in items
		if it.get("item_code")
	]
	if not rows:
		frappe.throw(_("Add at least one valid ingredient."))

	if doc:
		doc.set("items", [])
		for r in rows:
			doc.append("items", r)
	else:
		doc = frappe.get_doc({"doctype": "Product Bundle", "new_item_code": new_item_code, "items": rows})

	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	return {"name": doc.name}
