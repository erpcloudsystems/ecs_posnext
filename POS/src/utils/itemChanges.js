/** What changed on an item between two snapshots of the Product Editor, for the review before saving.
 * A snapshot is { area: { label: value } }. */
export function listChanges(before, after) {
	const changes = []
	for (const area of new Set([...Object.keys(before), ...Object.keys(after)])) {
		const old = before[area] || {}
		const now = after[area] || {}
		for (const label of new Set([...Object.keys(old), ...Object.keys(now)])) {
			const from = text(old[label])
			const to = text(now[label])
			if (from !== to) changes.push({ area, label, from, to })
		}
	}
	return changes
}

const text = (value) => (value === undefined || value === null ? "" : String(value))
