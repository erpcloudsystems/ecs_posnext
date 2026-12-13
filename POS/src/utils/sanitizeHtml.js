/**
 * Render server messages (frappe.throw HTML such as <strong> and <a href>) safely.
 * Only a few inline tags are kept; every other tag is dropped but its text is kept,
 * attributes are removed except a safe href on <a>, which opens in a new tab.
 * The result is safe to bind with v-html.
 */
const ALLOWED_TAGS = new Set(["STRONG", "B", "EM", "I", "A", "BR"])

function escapeHtml(text) {
	return text
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;")
}

function isSafeHref(href) {
	return /^(\/(?!\/)|https?:\/\/|#)/i.test((href || "").trim())
}

function renderNode(node) {
	if (node.nodeType === 3) return escapeHtml(node.textContent || "")
	if (node.nodeType !== 1) return ""
	const tag = node.tagName.toUpperCase()
	if (["SCRIPT", "STYLE"].includes(tag)) return ""
	const inner = Array.from(node.childNodes).map(renderNode).join("")
	if (!ALLOWED_TAGS.has(tag)) return inner
	if (tag === "BR") return "<br>"
	if (tag === "A") {
		const href = node.getAttribute("href")
		if (!isSafeHref(href)) return inner
		return `<a href="${escapeHtml(href.trim())}" target="_blank" rel="noopener noreferrer" class="underline font-medium">${inner}</a>`
	}
	const t = tag.toLowerCase()
	return `<${t}>${inner}</${t}>`
}

export function sanitizeHtml(value) {
	if (value === null || value === undefined) return ""
	const text = typeof value === "string" ? value : String(value)
	if (typeof document === "undefined") return escapeHtml(text.replace(/<[^>]*>/g, " "))
	const doc = new DOMParser().parseFromString(text, "text/html")
	return Array.from(doc.body.childNodes).map(renderNode).join("").trim()
}
