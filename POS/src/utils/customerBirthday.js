// Birthday is day + month only, stored on Customer.custom_birthday as "DD-MM"
export const ARABIC_MONTH_NAMES = [
	"يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
	"يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]

// Feb allows 29 since there is no year
const MONTH_LENGTHS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

/** Days to choose from, "01".."31", fewer once a shorter month is chosen. */
export function daysInMonth(month) {
	const length = month ? MONTH_LENGTHS[Number(month) - 1] : 31
	return Array.from({ length }, (_, i) => String(i + 1).padStart(2, "0"))
}

/** "DD-MM", or "" until both are chosen. */
export function joinBirthday(day, month) {
	return day && month ? `${day}-${month}` : ""
}

/**
 * Message for the cashier when the birthday is not complete, else null. Always
 * Arabic, whatever the screen language, so it is not passed through __().
 */
export function getBirthdayError(day, month) {
	return joinBirthday(day, month) ? null : "تاريخ ميلاد العميل مطلوب: اختار اليوم والشهر."
}
