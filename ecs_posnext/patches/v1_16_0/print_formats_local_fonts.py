"""
Make print formats' outside resources local (Google Fonts, api.qrserver.com QR).

Since Frappe 15.131 wkhtmltopdf may only fetch from the site itself, so these
print formats failed as PDF with "UnknownNetworkError". See ecs_posnext.print_assets.
"""

import frappe

from ecs_posnext.print_assets import localise


def execute():
	changed = False
	for pf in frappe.get_all(
		"Print Format",
		or_filters=[
			["html", "like", "%fonts.g%"],
			["css", "like", "%fonts.g%"],
			["html", "like", "%qrserver.com%"],
		],
		fields=["name", "html", "css", "print_format_type"],
	):
		jinja = (pf.print_format_type or "Jinja") == "Jinja"
		values = {}
		for field in ("html", "css"):
			new = localise(pf.get(field), jinja=jinja and field == "html")
			if new != pf.get(field):
				values[field] = new
		if values:
			frappe.db.set_value("Print Format", pf.name, values, update_modified=False)
			changed = True

	if changed:
		# Receipts already rendered by ecs_posnext still carry the old links.
		cache = frappe.cache()
		keys = list(cache.scan_iter("*ecs_posnext_print_render:*"))
		if keys:
			cache.delete(*keys)
		frappe.clear_cache()
