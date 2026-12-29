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
const RETRY_MS = 10 * 1000
const WATCH_MS = 10 * 1000
const JUMP_MS = 2000
const OFFSET_KEY = "pos_server_wall_offset"

// { wall, ticks }: what the server said, and when. `wall` is what its clock showed, counted as if it
// were UTC, so changing the time zone of the device while a screen is open does not move it either.
let anchor = null
let syncing = null
let started = false

// The parts of a server date/time counted as UTC, NaN when it is not one. Takes "9:05:3.12" too.
function wallTime(value) {
	const m = String(value ?? "").match(
		/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{1,2})(?::(\d{1,2})(?:\.(\d+))?)?)?/,
	)
	if (!m) return Number.NaN
	const ms = m[7] ? Number(m[7].slice(0, 3).padEnd(3, "0")) : 0
	return Date.UTC(+m[1], m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0), +(m[6] || 0), ms)
}

// The same reading on the device, for Date and toLocaleString() to show it as it is written
function onDevice(wall) {
	const d = new Date(wall)
	return new Date(
		d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(),
		d.getUTCHours(), d.getUTCMinutes(), d.getUTCSeconds(), d.getUTCMilliseconds(),
	).getTime()
}

function wallNow() {
	if (anchor) return anchor.wall + (performance.now() - anchor.ticks)
	const offset = savedOffset()
	const now = Date.now()
	return offset === null ? now - new Date(now).getTimezoneOffset() * 60000 : now + offset
}

/** A server date/time as milliseconds, NaN when it is not one. */
export function parseServerTime(value) {
	return value instanceof Date ? value.getTime() : onDevice(wallTime(value))
}

/** Now on the server, comparable with parseServerTime(). */
export const serverNow = () => onDevice(wallNow())

/** Milliseconds since a server date/time, for the timers. */
export const elapsedSince = (value) => Math.max(0, wallNow() - wallTime(value))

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
		const saved = localStorage.getItem(OFFSET_KEY)
		return saved === null || Number.isNaN(Number(saved)) ? null : Number(saved)
	} catch {
		return null
	}
}

export function syncServerTime() {
	syncing ??= (async () => {
		const asked = performance.now()
		try {
			const server = wallTime(await call("ecs_posnext.api.server_time.get_server_time"))
			if (Number.isNaN(server)) return
			const answered = performance.now()
			anchor = { wall: server + (answered - asked) / 2, ticks: answered }
			localStorage.setItem(OFFSET_KEY, String(Math.round(anchor.wall - Date.now())))
		} catch {
			// No connection: keep counting from the last answer
		} finally {
			syncing = null
			// With no answer yet the screens still follow the device, so ask again soon
			if (!anchor) setTimeout(syncServerTime, RETRY_MS)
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
