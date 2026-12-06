# Copyright (c) 2026, ECS and contributors
"""Kitchen Receipt: print combo picks in the section layout of the KDS Assembly screen.

Each section's name is printed with the chosen option under it, nested combo picks are
indented under their parent, fixed parts (made at their stations) are left out, add-ons
and "Without" items are printed, and each item's lines sit in one indented block so
they are clearly apart from the next item. Rows already arrive in Combo Components
order from the KDS ticket.

Applies to both "Kitchen Receipt" and "Kitchen Receipt - AR". Idempotent — a format is
skipped when already rewritten, or left untouched (with an Error Log) when it has been
edited by hand and no longer matches the expected text.
"""

import frappe

MARKER = "Section layout: each section's name"

FORMATS = ("Kitchen Receipt", "Kitchen Receipt - AR")

OLD_CHILDREN = '          {% for ch in ns.children %}\n            <span class="ms-2">{{ fmt_qty(ch.qty) }} - {{ ch.item_name }}{% if ch.kds_station %} [{{ ch.kds_station }}]{% endif %}</span>\n            {# Removed ingredients on the component #}\n            {% if ch.removed_ingredients and ch.removed_ingredients.strip().startswith(\'[\') %}\n              {% for ri in json.loads(ch.removed_ingredients) %}\n                <span class="ms-4 text-decoration-line-through">✕ {{ ri.item_name if ri is mapping else ri }}</span>\n              {% endfor %}\n            {% endif %}\n            {% if ch.special_notes %}<span class="ms-4 fst-italic">— {{ ch.special_notes }}</span>{% endif %}\n          {% endfor %}\n\n'

NEW_CHILDREN = '          {# Section layout: each section\'s name, the chosen option under it, nested picks\n             further in. Fixed parts are made at their stations and not listed. Everything\n             for this item sits in one indented block, apart from the next item. #}\n          <div style="margin-inline-start: 4px; padding-inline-start: 8px; border-inline-start: 2px solid #000;">\n          {% set ps = namespace(section=None, level=None) %}\n          {% for ch in ns.children if not ch.is_fixed %}\n            {% set lvl = ch.component_level or 1 %}\n            {% set pad = (lvl - 1) * 14 %}\n            {% if ch.section_name and (ch.section_name != ps.section or lvl != ps.level) %}\n              <span class="d-block" style="padding-inline-start: {{ pad }}px; font-size: 0.85em;">{{ ch.section_name }}</span>\n            {% endif %}\n            {% set ps.section = ch.section_name %}{% set ps.level = lvl %}\n            <span class="d-block fw-bold" style="padding-inline-start: {{ pad + 10 }}px;">{% if lvl > 1 %}↳ {% endif %}{{ ch.item_name }}{% if ch.qty and ch.qty|float > 1 %} ×{{ fmt_qty(ch.qty) }}{% endif %}{% if ch.kds_station %} [{{ ch.kds_station }}]{% endif %}</span>\n            {% if ch.addons and ch.addons.strip().startswith(\'[\') %}\n              <span class="d-block" style="padding-inline-start: {{ pad + 20 }}px;">+ {{ json.loads(ch.addons)|join(\' + \') }}</span>\n            {% endif %}\n            {% if ch.removed_ingredients and ch.removed_ingredients.strip().startswith(\'[\') %}\n              {% for ri in json.loads(ch.removed_ingredients) %}\n                {% if ri is mapping and ri.without %}\n                  <span class="d-block fw-bold" style="padding-inline-start: {{ pad + 20 }}px;">{{ _("Without {0}").format(ri.item_name) }}</span>\n                {% else %}\n                  <span class="d-block text-decoration-line-through" style="padding-inline-start: {{ pad + 20 }}px;">✕ {{ ri.item_name if ri is mapping else ri }}</span>\n                {% endif %}\n              {% endfor %}\n            {% endif %}\n            {% if ch.special_notes %}<span class="d-block fst-italic" style="padding-inline-start: {{ pad + 20 }}px; border: 1px solid #000; padding: 1px 4px;">— {{ ch.special_notes }}</span>{% endif %}\n          {% endfor %}\n          {# Add-ons of the item itself (e.g. cheese on the sandwich) #}\n          {% if it.addons and it.addons.strip().startswith(\'[\') %}\n            <span class="d-block fw-bold">+ {{ json.loads(it.addons)|join(\' + \') }}</span>\n          {% endif %}\n          </div>\n\n'

OLD_FIELDS = '      fields=["item_code", "item_name", "qty", "kds_station", "station_status",\n              "special_notes", "removed_ingredients", "is_component",\n              "combo_item_name", "combo_group_id", "idx", "is_addition", "source_invoice"],'

NEW_FIELDS = '      fields=["item_code", "item_name", "qty", "kds_station", "station_status",\n              "special_notes", "removed_ingredients", "is_component",\n              "combo_item_name", "combo_group_id", "idx", "is_addition", "source_invoice",\n              "section_name", "is_fixed", "component_level", "addons"],'


def execute():
	for name in FORMATS:
		if not frappe.db.exists("Print Format", name):
			continue

		html = frappe.db.get_value("Print Format", name, "html") or ""
		if MARKER in html:
			continue  # already rewritten
		if OLD_CHILDREN not in html or OLD_FIELDS not in html:
			frappe.log_error(
				title="KDS Print Format Patch",
				message="{0}: section-layout update skipped — the KDS item macro no longer matches "
				"the expected text, so it was left untouched.".format(name),
			)
			continue

		html = html.replace(OLD_CHILDREN, NEW_CHILDREN, 1).replace(OLD_FIELDS, NEW_FIELDS, 1)
		frappe.db.set_value("Print Format", name, "html", html)
	frappe.db.commit()
