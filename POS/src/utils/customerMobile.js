export const MIN_MOBILE_DIGITS = 11

/**
 * Digits only, with the Egyptian code dropped, so +20-010..., 2010... and 010...
 * are one number.
 */
export function normalizeMobile(mobile) {
	const raw = String(mobile || "")
		.replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
		.replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
		.trim()
	let digits = raw.replace(/[^0-9]/g, "")
	if (digits.startsWith("0020")) digits = digits.slice(4)
	else if (digits.startsWith("20") && (raw.startsWith("+") || digits.length === 12)) digits = digits.slice(2)
	// The code typed again in the number field: +20-2010...
	if (digits.startsWith("20") && digits.length === 12) digits = digits.slice(2)
	if (digits.length === 10 && digits.startsWith("1")) digits = `0${digits}`
	return digits
}

/**
 * What is wrong with a customer's mobile number: null, {type: "short"} or
 * {type: "duplicate", customer}. Empty is allowed. `customers` is the cached list,
 * passed when offline; online the server checks for duplicates.
 */
export function findMobileProblem(mobile, customers = []) {
	if (!String(mobile || "").trim()) return null
	const number = normalizeMobile(mobile)
	if (number.length < MIN_MOBILE_DIGITS) return { type: "short" }
	const customer = customers.find((c) => normalizeMobile(c.mobile_no) === number)
	return customer ? { type: "duplicate", customer } : null
}

/**
 * Message for the cashier, or null when the number is fine. Always Arabic, whatever
 * the screen language, so it is not passed through __().
 */
export function getMobileError(mobile, customers = []) {
	const problem = findMobileProblem(mobile, customers)
	if (!problem) return null
	if (problem.type === "short") return `رقم الموبايل لازم يكون ${MIN_MOBILE_DIGITS} رقم على الأقل.`
	return `رقم الموبايل ده متسجل قبل كده للعميل ${problem.customer.customer_name || problem.customer.name}.`
}

/**
 * Extra request params when saving a customer: `_lang` makes Frappe answer this one
 * request in Arabic, so the server's refusal is Arabic on an English screen too.
 */
export function mobileCheckParams(enabled) {
	return enabled ? { _lang: "ar" } : {}
}
