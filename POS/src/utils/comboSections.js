/** The sections of a combo as the Product Editor shows them, and back to Combo Component rows. */

export function extraPrices(text) {
	try {
		const list = typeof text === "string" ? JSON.parse(text || "[]") : text
		return Array.isArray(list) ? list : []
	} catch {
		return []
	}
}

/** Options the cashier picks from, those added on their own, and how many of each are not paused. */
export function sectionCounts(section) {
	const active = section.options
		.flatMap((o) => (o.has_variants ? (o.variants || []).map((v) => ({ ...v, paused: o.paused || v.paused })) : [o]))
		.filter((o) => o.item_code && !o.paused)
	const fixed = active.filter((o) => o.is_fixed).length
	return { fixed, choices: active.length - fixed }
}

/** One plain sentence on what this section means to the cashier. */
export function sectionMeaning(section, __) {
	if (section.paused) return __("Paused: the cashier does not see this section.")
	const { fixed, choices } = sectionCounts(section)
	const max = Math.max(section.max_qty || 1, 1)
	const min = Math.max(section.min_qty || 1, 1)
	if (!fixed && !choices) return __("No items yet.")
	const parts = []
	if (choices) {
		if (section.is_required && max === 1) parts.push(__("The cashier must choose one of {0}.", [choices]))
		else if (section.is_required) parts.push(min === max ? __("The cashier must choose {0} of {1}.", [min, choices]) : __("The cashier must choose from {0} to {1}, out of {2}.", [min, max, choices]))
		else parts.push(__("The cashier may choose up to {0} of {1}, or nothing.", [max, choices]))
	}
	if (fixed) parts.push(__("{0} added automatically, without a choice.", [fixed]))
	return parts.join(" ")
}

/** "Mumo +20 · Talabat +25" */
export function extraPriceText(option, __) {
	const lists = (option.extra_prices || []).filter((p) => p.price_list)
	const parts = lists.map((p) => `${p.price_list} +${Number(p.price) || 0}`)
	if (Number(option.extra_price)) parts.push(lists.length ? `${__("Others")} +${option.extra_price}` : `+${option.extra_price}`)
	return parts.join(" · ")
}

/** A name that no other section has: "Sauce" -> "Sauce 2". */
export function freeName(name, sections) {
	const used = new Set(sections.map((s) => (s.name || "").trim()))
	const base = (name || "").trim()
	let free = base
	for (let n = 2; base && used.has(free); n++) free = `${base} ${n}`
	return free
}

export function newOption(item) {
	return {
		item_code: item.item_code, item_name: item.item_name, has_variants: false, qty: 1,
		extra_price: 0, extra_prices: [], default_selected: false, is_fixed: false, allow_without: true, paused: false,
	}
}

export function toRows(sections) {
	const flag = (v) => (v ? 1 : 0)
	const rows = []
	for (const s of sections) {
		const shared = {
			section_name: (s.name || "").trim(), section_type: s.section_type || "Component", is_required: flag(s.is_required),
			min_qty: s.min_qty || 0, max_qty: s.max_qty || 1, section_paused: flag(s.paused),
		}
		const row = (o, more) => ({
			...shared, item_code: o.item_code, default_selected: flag(o.default_selected), is_fixed: flag(o.is_fixed),
			allow_without: o.allow_without === false ? 0 : 1, extra_price: Number(o.extra_price) || 0,
			extra_prices: JSON.stringify(o.extra_prices || []), lock_group: o.lock_group || "",
			show_bundle_in_pos: flag(o.show_bundle_in_pos), ...more,
		})
		for (const o of s.options) {
			if (o.has_variants)
				for (const v of (o.variants || []).filter((x) => x.item_code))
					rows.push(row(v, { qty: o.qty || v.qty || 1, is_standalone: 0, paused: flag(o.paused || v.paused), locked_attributes: JSON.stringify(o.locked_attributes || []) }))
			else if (o.item_code)
				rows.push(row(o, { qty: o.qty || 1, is_standalone: 1, paused: flag(o.paused), locked_attributes: typeof o.locked_attributes === "string" ? o.locked_attributes : "[]" }))
		}
	}
	return rows
}
