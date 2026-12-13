/**
 * Payment utility functions
 */

/**
 * Get emoji icon for payment method type
 * @param {string} type - Payment method type
 * @returns {string} Emoji icon
 */
export function getPaymentIcon(type) {
	const iconMap = {
		Cash: "💵",
		Card: "💳",
		Bank: "🏦",
		Phone: "📱",
		Wallet: "👛",
		Credit: "💚",
		"Credit Card": "💳",
		"Debit Card": "💳",
		"Mobile Money": "📱",
		Check: "🧾",
		"Gift Card": "🎁",
	}
	return iconMap[type] || "💰"
}

/**
 * Talabat orders can only be paid with Cash or the Talabat card ("Credit Card Talabat").
 * Mode names carry branch suffixes ("Cash Smouha"), so match by keyword. Mirrors
 * ecs_posnext.api.sales_invoice_hooks.is_talabat_payment_mode_allowed (enforced on the server).
 */
export function isPaymentModeAllowedForOrderType(modeOfPayment, orderType) {
	// Talabat orders: Cash / Talabat card only. Every other order: never the Talabat card.
	if ((orderType || "") === "Talabat") return isTalabatPaymentModeAllowed(modeOfPayment)
	return !(modeOfPayment || "").toLowerCase().includes("talabat")
}

export function isTalabatPaymentModeAllowed(modeOfPayment) {
	const mode = (modeOfPayment || "").toLowerCase()
	if (!mode) return true
	if (mode.includes("talabat")) return true
	if (mode.includes("insta") || mode.includes("vodafone")) return false
	if (mode.includes("credit") || mode.includes("card") || mode.includes("visa")) return false
	return mode.includes("cash")
}
