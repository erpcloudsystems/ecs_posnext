/**
 * Realtime Orders Composable
 *
 * Singleton module that:
 *  - Subscribes to `pos_order_changed` socket events
 *  - Auto-retries until the socket is ready (bootstrap is async)
 *  - Calls registered handlers on any order change
 *  - Tracks how much waits on Need My Action (orders, return requests, failed deliveries,
 *    coupon and customer requests) for the sidebar badge
 *  - Plays a chime and shows a message when something new waits there
 */

import { ref, readonly } from "vue"
import { isForThisDevice } from "@/composables/useBranchScope"
import { call } from "@/utils/apiWrapper"
import { useBootstrapStore } from "@/stores/bootstrap"

const EVENT_NAME = "pos_order_changed"

// ── Singleton state ──────────────────────────────────────────────────────────
const isListening = ref(false)
const pendingCount = ref(0)

/** @type {Set<Function>} */
const changeHandlers = new Set()

let retryTimer = null
let audioCtx = null

// ── Audio ────────────────────────────────────────────────────────────────────

function getAudioContext() {
	if (!audioCtx) {
		audioCtx = new (window.AudioContext || window.webkitAudioContext)()
	}
	return audioCtx
}

export function playNewOrderSound() {
	try {
		const ctx = getAudioContext()
		const tones = [
			{ freq: 880, start: 0, duration: 0.18 },
			{ freq: 1100, start: 0.22, duration: 0.22 },
		]
		tones.forEach(({ freq, start, duration }) => {
			const osc = ctx.createOscillator()
			const gain = ctx.createGain()
			osc.connect(gain)
			gain.connect(ctx.destination)
			osc.type = "sine"
			osc.frequency.value = freq
			const t = ctx.currentTime + start
			gain.gain.setValueAtTime(0, t)
			gain.gain.linearRampToValueAtTime(0.35, t + 0.02)
			gain.gain.exponentialRampToValueAtTime(0.001, t + duration)
			osc.start(t)
			osc.stop(t + duration)
		})
	} catch {
		// AudioContext may be blocked before first user gesture — silently ignore
	}
}

// ── Pending count ────────────────────────────────────────────────────────────

let knownPending = null
const alertedKeys = new Set()
let pollTimer = null

const keyOf = (item) => `${item.kind}:${item.name}`

// Safety net for the realtime socket: compare what waits on Need My Action with the previous
// answer and alert on anything new in it (first fetch only remembers, it never alerts).
function detectNewPending(items) {
	const waiting = new Map(items.map((item) => [keyOf(item), item]))
	for (const key of [...alertedKeys]) {
		if (!waiting.has(key)) alertedKeys.delete(key)
	}
	// Someone else acted on it: the message goes away here too
	if (actionAlert.value?.fromList && !alertedKeys.size && knownPending !== null) actionAlert.value = null
	if (knownPending !== null) {
		const fresh = [...waiting].filter(([key]) => !knownPending.has(key) && !alertedKeys.has(key))
		if (fresh.length) notifyFromPoll(fresh.map(([, item]) => item))
	}
	knownPending = new Set(waiting.keys())
}

function notifyFromPoll(fresh) {
	if (!useBootstrapStore().hasFeature("need_my_action")) return
	fresh.forEach((item) => alertedKeys.add(keyOf(item)))
	playNewOrderSound()
	actionAlert.value = {
		kind: fresh[0].kind,
		fromList: true,
		invoice: fresh[0].label,
		count: (actionAlert.value?.count || 0) + fresh.length,
		at: Date.now(),
	}
}

function startPolling() {
    if (pollTimer) return
    pollTimer = setInterval(() => {
        try {
            if (useBootstrapStore().hasFeature("need_my_action")) refreshPendingCount()
        } catch { /* ignore */ }
    }, 10000)
}

export async function refreshPendingCount() {
	try {
		if (!useBootstrapStore().hasFeature("need_my_action")) return
		const waiting = (await call("ecs_posnext.api.need_my_action.get_waiting")) || []
		pendingCount.value = waiting.length
		detectNewPending(waiting)
	} catch {
		// Non-fatal — sidebar badge stays at last known value
	}
}

// ── Socket listener ──────────────────────────────────────────────────────────

// ── Need My Action alert (roles in POS Feature Access "need_my_action") ─────────
const ACTION_EVENTS = ["create", "reject", "return_to_action"]
const actionAlert = ref(null)

function dismissActionAlert() {
	actionAlert.value = null
}

function unlockAudio() {
	try { getAudioContext().resume() } catch { /* ignore */ }
}

/** Sound + a message that stays until dismissed. Returns true when it handled the event. */
function notifyNeedMyAction(data) {
	const action = data?.action
	if (!ACTION_EVENTS.includes(action)) return false
	if (!useBootstrapStore().hasFeature("need_my_action")) return false
	const profile = (data.pos_profile || "").toLowerCase()
	if (action === "create" && !profile.includes("call center")) return false
	if (data.invoice_name) {
		const key = `order:${data.invoice_name}`
		if (action === "create" && alertedKeys.has(key)) return true
		alertedKeys.add(key)
	}
	playNewOrderSound()
	actionAlert.value = {
		kind: action === "create" ? "order" : action,
		fromList: action === "create",
		invoice: data.invoice_name || "",
		count: (actionAlert.value?.count || 0) + 1,
		at: Date.now(),
	}
	return true
}

function handleOrderChanged(data) {
	// Notify all registered page-level handlers
	changeHandlers.forEach((fn) => {
		try { fn(data) } catch { /* ignore */ }
	})

	if (notifyNeedMyAction(data)) {
		refreshPendingCount()
		return
	}

	// Sound only for new Call Center drafts — and only on the branch the order is for
	// (the Call Center itself hears every branch)
	if (data?.action === "create") {
		const profile = (data.pos_profile || "").toLowerCase()
		if (profile.includes("call center") && isForThisDevice(data)) {
			playNewOrderSound()
		}
	}

	// Keep sidebar badge accurate
	refreshPendingCount()
}

function startListening() {
	if (isListening.value) return

	if (!window.frappe?.realtime) {
		// Socket not ready yet (bootstrap still loading) — retry shortly
		clearTimeout(retryTimer)
		retryTimer = setTimeout(startListening, 400)
		return
	}

	clearTimeout(retryTimer)
	retryTimer = null
	window.frappe.realtime.on(EVENT_NAME, handleOrderChanged)
	// Requests are not order changes: they have events of their own
	for (const event of ["delivery_return_request_changed", "coupon_request_changed"]) {
		window.frappe.realtime.on(event, refreshPendingCount)
	}
	isListening.value = true
	document.addEventListener("click", unlockAudio, { once: true })
}

// ── Public API ───────────────────────────────────────────────────────────────

/**
 * Register a handler called on every pos_order_changed event.
 * Automatically starts the socket listener (with retry until socket is ready).
 * Returns an unregister cleanup function.
 *
 * @param {Function} fn
 * @returns {Function} cleanup
 */
function onOrderChanged(fn) {
	changeHandlers.add(fn)
	// Auto-start listener as soon as first handler is registered
	startListening()
	return () => changeHandlers.delete(fn)
}

/**
 * Call once (from main.js after socket setup) to fetch initial pending count
 * and kick off the listener for the sidebar badge even when no page has
 * registered a handler yet.
 */
function init() {
	refreshPendingCount()
	startListening()
	startPolling()
}

export function useRealtimeOrders() {
	return {
		pendingCount: readonly(pendingCount),
		actionAlert: readonly(actionAlert),
		dismissActionAlert,
		isListening: readonly(isListening),
		init,
		startListening,
		onOrderChanged,
		refreshPendingCount,
		playNewOrderSound,
	}
}
