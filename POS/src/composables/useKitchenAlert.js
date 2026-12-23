/**
 * The banner and the alarm of a kitchen screen, for a returned / cancelled order and for
 * added items. Fed by the live event and by the regular refresh, so a missed event still alerts.
 */
import { onUnmounted, ref } from "vue"

const REPEAT_MS = 15000

export function useKitchenAlert({ playAlarm, playAddition }) {
	const alert = ref(null)
	const settings = ref({ alarm_on_return: 1, alarm_seconds: 30 })
	let bannerTimer = null
	let alarmTimer = null
	let last = { key: "", at: 0 }

	const seconds = () => Number(settings.value.alarm_seconds) || 30

	function stopAlarm() {
		clearInterval(alarmTimer)
		alarmTimer = null
	}
	function startAlarm(sound, every) {
		stopAlarm()
		let elapsed = 0
		sound()
		alarmTimer = setInterval(() => {
			elapsed += every
			if (elapsed >= seconds()) return stopAlarm()
			sound()
		}, every * 1000)
	}

	function show(data) {
		const kind = {
			order_addition: "addition",
			order_partially_returned: "partial",
			order_returned: "returned",
			order_cancelled: "cancelled",
			order_needs_action: "needs_action",
		}[data?.action]
		if (!kind) return
		const fromCallCenter = !!data.is_call_center || /call/i.test(data.returned_source || "")
		if (kind === "needs_action" && !fromCallCenter) return
		if (kind === "returned" || kind === "cancelled") {
			if (!Number(settings.value.alarm_on_return ?? 1)) return
			// The kitchen had already finished it: nothing to stop
			if (data.on_board === false && !fromCallCenter) return
		}
		const number = data.number || data.invoice
		const items = (data.returned_items || []).join("\n")
		// The live event and the refresh right after it report the same thing once
		const key = [kind, number, kind === "returned" || kind === "cancelled" ? "" : items].join("|")
		if (key === last.key && Date.now() - last.at < REPEAT_MS) return
		last = { key, at: Date.now() }

		alert.value = { kind, number, items, text: alertText(kind, fromCallCenter) }
		if (kind === "addition") startAlarm(playAddition, 2)
		else startAlarm(playAlarm, 1)
		clearTimeout(bannerTimer)
		bannerTimer = setTimeout(() => { alert.value = null }, Math.max(seconds(), 30) * 1000)
	}

	function close() {
		alert.value = null
		stopAlarm()
	}

	onUnmounted(() => { stopAlarm(); clearTimeout(bannerTimer) })
	return { alert, settings, show, close, stopAlarm }
}

function alertText(kind, fromCallCenter) {
	if (kind === "addition") return "➕ ITEMS ADDED"
	if (kind === "partial") return "⚠ ITEM CANCELLED"
	if (kind === "needs_action") return "⚠ طلب مرتجع يحتاج موافقتك"
	if (kind === "returned") return fromCallCenter ? "↩ مرتجع من الكول سنتر" : "↩ مرتجع — أوقفوا التحضير"
	return fromCallCenter ? "❌ إلغاء من الكول سنتر" : "❌ إلغاء — أوقفوا التحضير"
}
