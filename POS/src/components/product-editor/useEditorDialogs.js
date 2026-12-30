import { reactive } from "vue"

/** The two windows of the Product Editor. Only one can be open, so nothing ever opens on top of
 * another: `pickItems` chooses items, `ask` is a question with buttons. Both answer a promise. */
export const picker = reactive({ show: false, title: "", hint: "", kind: "all", kinds: [], multiple: false, taken: [], done: null })
export const question = reactive({ show: false, title: "", text: "", choices: [], done: null })

function finish(state, value) {
	const done = state.done
	state.show = false
	state.done = null
	done?.(value)
}

/** Items chosen by the user, or [] when the window is closed. */
export function pickItems({ title, hint = "", kinds = ["all"], multiple = false, taken = [] }) {
	closeAll()
	return new Promise((done) => Object.assign(picker, { show: true, title, hint, kinds, kind: kinds[0], multiple, taken, done }))
}

/** The `value` of the button that was clicked, or null. */
export function ask({ title, text = "", choices }) {
	closeAll()
	return new Promise((done) => Object.assign(question, { show: true, title, text, choices, done }))
}

/** The quantity of an item put in place of another one. Above one it may only suit the old item. */
export async function keptQuantity(qty, name) {
	if (!(Number(qty) > 1)) return qty
	const answered = await ask({
		title: __("How many of {0}?", [name]),
		text: __("The old item had a quantity of {0}. Keep it only when it is right for the new item too.", [String(qty)]),
		choices: [{ value: 1, label: __("Start from 1") }, { value: qty, label: __("Keep {0}", [String(qty)]) }],
	})
	return answered || 1
}

export const finishPicker = (items) => finish(picker, items)
export const answer = (value) => finish(question, value)

export function closeAll() {
	if (picker.show) finish(picker, [])
	if (question.show) finish(question, null)
}
