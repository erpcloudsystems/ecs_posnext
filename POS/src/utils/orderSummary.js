// What an order is worth and what came back, additions included. Shared by the order screens
// so that they never disagree.

const sumOf = (order, field) =>
	[order, ...(order.supplements || [])].reduce((sum, inv) => sum + (Number.parseFloat(inv[field]) || 0), 0)

export const grossTotal = (order) => sumOf(order, "grand_total")
export const returnedTotal = (order) => sumOf(order, "returned_total")
export const netTotal = (order) => grossTotal(order) - returnedTotal(order)
export const amountDue = (order) =>
	order.chain_outstanding ?? order._combined_outstanding ?? order.outstanding_amount ?? 0

/** How many of this row came back. The server counts per item, so equal rows share the count. */
export function returnedQty(inv, idx) {
	const code = inv.items[idx].item_code
	let left = (inv.returned_items || []).reduce((sum, r) => sum + (r.item_code === code ? Number(r.qty) : 0), 0)
	for (const row of inv.items.slice(0, idx)) if (row.item_code === code) left -= Number(row.qty)
	return Math.max(0, Math.min(Number(inv.items[idx].qty), left))
}
