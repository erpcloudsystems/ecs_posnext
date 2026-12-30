/**
 * The sound of every alert: new orders, Need My Action, the Dispatcher and the kitchen screens.
 * How loud it is belongs to the device, because a kitchen is louder than an office.
 */
import { ref, watch } from "vue"

const KEY = "ecs_posnext_alert_volume"
const DEFAULT_VOLUME = 80
export const MIN_VOLUME = 10

// The tones are pushed above full scale and a limiter holds them there: louder to the ear than a
// clean tone, without crackling. The volume of the device is applied after it.
const BOOST = 5

function savedVolume() {
	try {
		const saved = Number(localStorage.getItem(KEY))
		return saved >= MIN_VOLUME && saved <= 100 ? saved : DEFAULT_VOLUME
	} catch {
		return DEFAULT_VOLUME
	}
}

/** 10 to 100, kept on this device. */
export const alertVolume = ref(savedVolume())

watch(alertVolume, (volume) => {
	try { localStorage.setItem(KEY, String(volume)) } catch { /* storage blocked */ }
})

let context = null
let input = null
let output = null

function audio() {
	if (!context) {
		context = new (window.AudioContext || window.webkitAudioContext)()
		const limiter = context.createDynamicsCompressor()
		limiter.threshold.value = -6
		limiter.knee.value = 0
		limiter.ratio.value = 20
		limiter.attack.value = 0.002
		limiter.release.value = 0.1
		input = context.createGain()
		input.gain.value = BOOST
		output = context.createGain()
		input.connect(limiter)
		limiter.connect(output)
		output.connect(context.destination)
	}
	if (context.state === "suspended") context.resume()
	return context
}

/** Browsers allow sound only after a click or a key press on the page. */
export function unlockAlertSound() {
	try { audio() } catch { /* no sound on this device */ }
}

if (typeof window !== "undefined") {
	for (const event of ["pointerdown", "keydown"]) window.addEventListener(event, unlockAlertSound, { capture: true })
}

/** Plays tones: [{ freq, start, dur, vol }], times in seconds, vol from 0 to 1. */
export function playTones(tones) {
	try {
		const ctx = audio()
		output.gain.value = (alertVolume.value / 100) ** 1.5
		for (const { freq, start, dur, vol = 0.5 } of tones) {
			const at = ctx.currentTime + start
			const tone = ctx.createOscillator()
			const gain = ctx.createGain()
			tone.type = "triangle"
			tone.frequency.value = freq
			gain.gain.setValueAtTime(0.0001, at)
			gain.gain.exponentialRampToValueAtTime(vol, at + 0.01)
			gain.gain.setValueAtTime(vol, at + dur * 0.7)
			gain.gain.exponentialRampToValueAtTime(0.0001, at + dur)
			tone.connect(gain)
			gain.connect(input)
			tone.start(at)
			tone.stop(at + dur + 0.02)
		}
	} catch { /* sound is blocked until the first click */ }
}

export function playNewOrderTones() {
	playTones([
		{ freq: 880, start: 0, dur: 0.18 },
		{ freq: 1100, start: 0.2, dur: 0.18 },
		{ freq: 1320, start: 0.4, dur: 0.3 },
	])
}
