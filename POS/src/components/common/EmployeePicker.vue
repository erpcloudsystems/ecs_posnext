<template>
	<div>
		<div class="relative">
			<input
				v-model="text"
				type="text"
				:placeholder="otherBranches ? __('Search all branches...') : __('Search employee...')"
				class="w-full px-3 py-2.5 border rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
				:class="modelValue ? 'border-green-400' : 'border-gray-300'"
				@focus="search"
				@input="onInput"
			/>
			<div v-if="employees.length" class="absolute z-[60] left-0 right-0 mt-1 bg-white border border-gray-200 rounded-lg shadow-xl max-h-48 overflow-auto">
				<button
					v-for="emp in employees"
					:key="emp.name"
					type="button"
					@click="pick(emp)"
					class="w-full text-start px-3 py-2 text-sm hover:bg-blue-50 border-b border-gray-50 last:border-0"
				>
					<span class="font-medium text-gray-900">{{ emp.employee_name }}</span>
					<span class="text-xs text-gray-400 ms-2">{{ emp.name }}</span>
					<span v-if="otherBranches && emp.branch" class="text-xs text-gray-400 ms-2">{{ emp.branch }}</span>
				</button>
			</div>
		</div>

		<!-- The branch's own people first; anybody else needs the manager once more -->
		<button
			v-if="!otherBranches && !asking"
			type="button"
			class="mt-2 text-sm font-medium text-blue-700 underline"
			@click="ask"
		>{{ __("Employee of Another Branch") }}</button>
		<div v-if="asking" class="mt-2 flex items-start gap-2">
			<div class="flex-1">
				<input
					ref="passwordRef"
					v-model="password"
					type="text"
					data-secret
					autocomplete="off"
					:placeholder="__('Manager Password')"
					class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
					@keyup.enter="approve"
				/>
				<p v-if="error" class="mt-1 text-sm text-red-600">{{ error }}</p>
			</div>
			<button
				type="button"
				:disabled="!password || checking"
				class="px-3 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg disabled:opacity-50"
				@click="approve"
			>{{ __("Confirm") }}</button>
		</div>
	</div>
</template>

<script setup>
import { call } from "frappe-ui"
import { nextTick, ref, watch } from "vue"

const props = defineProps({
	modelValue: { type: String, default: null },
	// The order decides the branch whose people are listed
	salesInvoice: { type: String, default: null },
	posProfile: { type: String, default: null },
})
const emit = defineEmits(["update:modelValue"])

const text = ref("")
const employees = ref([])
const otherBranches = ref(false)
const asking = ref(false)
const password = ref("")
const passwordRef = ref(null)
const checking = ref(false)
const error = ref("")
let request = 0

async function search() {
	if (props.modelValue) return
	const current = ++request
	let rows = []
	try {
		rows = (await call("ecs_posnext.api.charge_employee.search", {
			txt: text.value,
			sales_invoice: props.salesInvoice,
			other_branches: otherBranches.value ? 1 : 0,
		})) || []
	} catch {
		rows = []
	}
	if (current === request) employees.value = rows
}

function onInput() {
	emit("update:modelValue", null)
	nextTick(search)
}

function pick(emp) {
	request++
	text.value = emp.employee_name
	employees.value = []
	emit("update:modelValue", emp.name)
}

async function ask() {
	asking.value = true
	employees.value = []
	await nextTick()
	passwordRef.value?.focus()
}

async function approve() {
	if (!password.value || checking.value) return
	checking.value = true
	error.value = ""
	try {
		const res = await call("ecs_posnext.api.charge_employee.approve_other_branch", {
			password: password.value,
			pos_profile: props.posProfile,
		})
		if (!res?.valid) {
			error.value = res?.message || __("Password is incorrect. Please try again.")
			return
		}
		asking.value = false
		otherBranches.value = true
		text.value = ""
		emit("update:modelValue", null)
		nextTick(search)
	} catch {
		error.value = __("Password is incorrect. Please try again.")
	} finally {
		password.value = ""
		checking.value = false
	}
}

// Another order: start again from its own branch
watch(
	() => props.salesInvoice,
	() => {
		request++
		text.value = ""
		employees.value = []
		otherBranches.value = false
		asking.value = false
		emit("update:modelValue", null)
	},
)
</script>
