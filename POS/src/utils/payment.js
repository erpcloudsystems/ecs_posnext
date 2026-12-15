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
 * Cash to keep after a loyalty redemption lowered what the cashier must collect.
 *
 * Cash that only covered the old due is cut to the new due, otherwise the redeemed
 * value would be handed out as change. A larger note (it already had change) is kept
 * while some cash is still due, so the change shown stays right.
 *
 * @param {number} cash - Cash already entered
 * @param {number} oldDue - Due in cash before the redemption
 * @param {number} newDue - Due in cash after the redemption
 * @returns {number} Cash to keep
 */
export function cashAfterRedemption(cash, oldDue, newDue) {
	const due = Math.max(newDue, 0)
	if (cash <= due) return cash
	return due > 0 && cash > oldDue ? cash : due
}
