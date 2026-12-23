/** Kitchen ticket rows: grouping them by item, and counting what is really to be prepared. */

// Rows arrive in ticket order: each parent is immediately followed by its own
// components. Walk them in that order and attach every component to the parent it
// follows, so a group id shared by two parents (older tickets, before group ids were
// made unique per invoice) can no longer hand the same components to both of them.
export function groupKitchenItems(items) {
	const groups = []
	let current = null
	for (const item of items || []) {
		if (!item.is_component) {
			current = { ...item, children: [] }
			groups.push(current)
			continue
		}
		const gid = item.combo_group_id || ""
		if (current && (current.combo_group_id || "") === gid) {
			current.children.push(item)
			continue
		}
		// Orphan component (its parent row is not on this ticket) — show it on its own.
		const orphan = { ...item, item_name: item.combo_item_name || item.item_name, children: [item] }
		groups.push(orphan)
		current = null
	}
	return groups
}

// A combo is a heading for its picks, unless it has a station of its own. An item whose only
// parts come from its recipe (the fries of a meal) is food itself and is counted with them.
function isHeading(row, parts) {
	return parts.length > 0 && !row.kds_station
}

/** What the kitchen has to make for one order: [{ item_name, station, qty }].
 * A component's quantity is for one piece of its item. Returned orders, cancelled items and
 * items finished before an addition are not counted. */
export function prepLines(order) {
	if (order.status === "Returned") return []
	const lines = []
	const add = (row, qty) => lines.push({
		item_name: row.item_name || row.item_code || "?",
		station: row.kds_station || "",
		qty,
	})
	for (const group of groupKitchenItems(order.items)) {
		if (group.is_cancelled || group.done_before) continue
		const rows = group.children
		const qty = Number(group.qty) || 0
		if (group.is_component) {
			add(rows[0], qty)
			continue
		}
		if (!isHeading(group, group.selected_components ? rows : [])) add(group, qty)
		rows.forEach((row, i) => {
			const level = row.component_level || 1
			const inside = []
			for (const next of rows.slice(i + 1)) {
				if ((next.component_level || 1) <= level) break
				inside.push(next)
			}
			if (row.is_cancelled || isHeading(row, inside.filter((r) => !r.is_fixed))) return
			add(row, (Number(row.qty) || 0) * qty)
		})
	}
	return lines
}

/** Total of each item over many orders, biggest first. `byStation` keeps stations apart. */
export function sumPrepLines(orders, { byStation = false } = {}) {
	const map = new Map()
	for (const order of orders || []) {
		for (const line of prepLines(order)) {
			const key = byStation ? `${line.station}||${line.item_name}` : line.item_name
			const row = map.get(key) || { key, item_name: line.item_name, station: line.station, qty: 0 }
			row.qty += line.qty
			map.set(key, row)
		}
	}
	return [...map.values()].sort((a, b) => b.qty - a.qty)
}
