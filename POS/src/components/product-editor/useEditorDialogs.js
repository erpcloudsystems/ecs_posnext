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

export const finishPicker = (items) => finish(picker, items)
export const answer = (value) => finish(question, value)

export function closeAll() {
	if (picker.show) finish(picker, [])
	if (question.show) finish(question, null)
}
