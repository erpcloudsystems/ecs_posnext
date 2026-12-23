/**
 * The clock of the POS screens: the server's, not the device's.
 *
 * Orders, shifts and business days are stamped by the server. A device with a wrong clock or
 * time zone used to show wrong waiting times, "late" orders and yesterday's date. The time is
 * asked from the server and carried on by performance.now(), which changing the device clock
 * does not move.
 *
 * Server times have no zone ("2026-12-23 19:30:05"). They are read, compared and shown as they
 * are written, so the zone of the device does not matter either.
 */

import { call } from "@/utils/apiWrapper"

const RESYNC_MS = 5 * 60 * 1000
const WATCH_MS = 10 * 1000
const JUMP_MS = 2000
const OFFSET_KEY = "pos_server_time_offset"

let anchor = null // { server, ticks }: what the server said, and when
let syncing = null
let started = false

/** A server date/time as milliseconds, NaN when it is not one. Takes "9:05:3.12" too. */
export function parseServerTime(value) {
	if (value instanceof Date) return value.getTime()
	const m = String(value ?? "").match(
		/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{1,2})(?::(\d{1,2})(?:\.(\d+))?)?)?/,
	)
	if (!m) return Number.NaN
	const ms = m[7] ? Number(m[7].slice(0, 3).padEnd(3, "0")) : 0
	return new Date(+m[1], m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0), +(m[6] || 0), ms).getTime()
}

/** Now on the server, comparable with parseServerTime(). */
export function serverNow() {
	if (anchor) return anchor.server + (performance.now() - anchor.ticks)
	return Date.now() + savedOffset()
}

/** Milliseconds since a server date/time, for the timers. */
export const elapsedSince = (value) => Math.max(0, serverNow() - parseServerTime(value))

export const serverDate = () => new Date(serverNow())

/** The server's date as YYYY-MM-DD, `days` from today. */
export function serverToday(days = 0) {
	const d = serverDate()
	d.setDate(d.getDate() + days)
	const two = (n) => String(n).padStart(2, "0")
	return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`
}

/** "07:32 PM" of a server date/time, or of a posting date and time. "" when there is none. */
export function formatServerTime(value, time) {
	const at = parseServerTime(time === undefined ? value : `${value} ${time}`)
	return Number.isNaN(at) ? "" : new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
}

// Opening with no connection: the difference seen last time is the best guess there is
function savedOffset() {
	try {
		return Number(localStorage.getItem(OFFSET_KEY)) || 0
	} catch {
		return 0
	}
}

export function syncServerTime() {
	syncing ??= (async () => {
		const asked = performance.now()
		try {
			const server = parseServerTime(await call("ecs_posnext.api.server_time.get_server_time"))
			if (Number.isNaN(server)) return
			const answered = performance.now()
			anchor = { server: server + (answered - asked) / 2, ticks: answered }
			localStorage.setItem(OFFSET_KEY, String(Math.round(anchor.server - Date.now())))
		} catch {
			// No connection: keep counting from the last answer
		} finally {
			syncing = null
		}
	})()
	return syncing
}

/** Called once, when the POS opens. Resolves with the first answer, or after `wait` ms. */
export function startServerClock(wait = 1500) {
	if (!started) {
		started = true
		setInterval(syncServerTime, RESYNC_MS)
		window.addEventListener("online", syncServerTime)
		// The two clocks of the device part ways when it sleeps or its time is changed
		let last = Date.now() - performance.now()
		setInterval(() => {
			const gap = Date.now() - performance.now()
			if (Math.abs(gap - last) > JUMP_MS) syncServerTime()
			last = gap
		}, WATCH_MS)
	}
	return Promise.race([syncServerTime(), new Promise((resolve) => setTimeout(resolve, wait))])
}
