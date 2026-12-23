import { call } from "frappe-ui"

// Used only when the list cannot be read, so a return is never stuck. Same texts as
// ecs_posnext.api.return_request.RETURN_REASON_TYPES.
const FALLBACK = [
	"رغبة عميل في مرتجع مع توضيح السبب",
	"المرتجع بسبب خطأ في التشغيل مع توضيح السبب",
	"المرتجع تلف المنتج مع توضيح السبب",
	"المرتجع من الكول سنتر مع توضيح السبب",
].map((reason) => ({ reason }))

/** Return reasons from the POS Return Reason list, in their order. */
export async function fetchReturnReasons() {
	try {
		const rows = await call("ecs_posnext.api.return_request.get_return_reasons")
		return rows?.length ? rows : FALLBACK
	} catch (error) {
		console.error("Could not load the return reasons:", error)
		return FALLBACK
	}
}

/** Short text for a button: English users get the English text when there is one. */
export function returnReasonLabel(row) {
	const lang = window.frappe?.boot?.lang || document.documentElement.lang || ""
	if (row.reason_en && lang.startsWith("en")) return row.reason_en
	return row.reason.replace(/\s*مع توضيح السبب\s*$/, "")
}
