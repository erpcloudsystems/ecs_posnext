<template>
	<Dialog v-model="show" :options="{ title: __('Take Cash From Drawer'), size: 'md' }">
		<template #body-content>
			<form class="flex flex-col gap-4" @submit.prevent="submit">
				<div>
					<label class="block text-sm font-medium text-gray-700 mb-1">{{ __("Amount") }}</label>
					<input
						v-model="amount"
						type="number"
						min="0"
						step="0.01"
						inputmode="decimal"
						class="w-full px-3 py-2.5 border border-gray-300 rounded-lg text-lg font-semibold focus:ring-2 focus:ring-blue-500 outline-none"
					/>
				</div>
				<div>
					<p class="text-sm font-medium text-gray-700 mb-1">{{ __("Where does the cash go?") }}</p>
					<div class="grid grid-cols-2 gap-2">
						<button
							v-for="opt in targets"
							:key="opt.value"
							type="button"
							:aria-pressed="sentTo === opt.value"
							class="min-h-[48px] px-2 rounded-xl border-2 text-sm font-bold"
							:class="sentTo === opt.value ? 'border-blue-500 bg-blue-50 text-blue-800' : 'border-gray-200 bg-white text-gray-700'"
							@click="sentTo = opt.value"
						>{{ opt.label }}</button>
					</div>
				</div>
				<div>
					<label class="block text-sm font-medium text-gray-700 mb-1">{{ __("Remarks") }}</label>
					<input
						v-model="remarks"
						type="text"
						class="w-full px-3 py-2.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
					/>
				</div>
				<div>
					<label class="block text-sm font-medium text-gray-700 mb-1">{{ __("Manager Password") }}</label>
					<input
						v-model="password"
						type="text"
						data-secret
						autocomplete="off"
						class="w-full px-3 py-2.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
					/>
				</div>
				<p v-if="error" class="text-sm text-red-600">{{ error }}</p>
				<Button type="submit" variant="solid" size="lg" :loading="saving" :disabled="!ready">
					{{ __("Take Cash") }}
				</Button>
			</form>

			<!-- The cashier sees what left the drawer in this shift -->
			<div v-if="rows.length" class="mt-5 border-t border-gray-200 pt-3">
				<p class="text-sm font-medium text-gray-700 mb-2">{{ __("Taken in this shift") }}</p>
				<div v-for="row in rows" :key="row.reference_name" class="flex justify-between gap-3 py-1.5 text-sm">
					<span class="text-gray-700">
						{{ time(row.taken_on) }} · {{ row.taken_by }} · {{ __(row.sent_to) }}
					</span>
					<span class="font-semibold text-gray-900">{{ Number(row.amount).toFixed(2) }}</span>
				</div>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { useToast } from "@/composables/useToast"
import { parseError, pickServerMessage } from "@/utils/errorHandler"
import { Button, Dialog, call } from "frappe-ui"
import { computed, ref, watch } from "vue"

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(["update:modelValue"])
const { showSuccess } = useToast()

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})
const targets = [
	{ value: "custody", label: __("Branch Custody") },
	{ value: "treasury", label: __("Main Treasury") },
]
const amount = ref("")
const sentTo = ref("custody")
const remarks = ref("")
const password = ref("")
const error = ref("")
const saving = ref(false)
const rows = ref([])
const ready = computed(() => Number(amount.value) > 0 && !!password.value)

const time = (value) => String(value || "").slice(11, 16)

async function load() {
	try {
		rows.value = (await call("ecs_posnext.api.drawer.get_withdrawals")) || []
	} catch {
		rows.value = []
	}
}

async function submit() {
	if (!ready.value || saving.value) return
	saving.value = true
	error.value = ""
	try {
		const res = await call("ecs_posnext.api.drawer.withdraw", {
			amount: amount.value,
			sent_to: sentTo.value,
			password: password.value,
			remarks: remarks.value,
		})
		if (!res?.success) {
			error.value = res?.message || __("Password is incorrect. Please try again.")
			return
		}
		showSuccess(__("{0} was taken from the drawer by {1}", [Number(amount.value).toFixed(2), res.manager]))
		amount.value = ""
		remarks.value = ""
		load()
	} catch (e) {
		error.value = pickServerMessage(e)
			? parseError(e).message
			: __("The cash was not taken. Please try again.")
	} finally {
		password.value = ""
		saving.value = false
	}
}

watch(show, (open) => {
	if (!open) return
	amount.value = ""
	sentTo.value = "custody"
	remarks.value = ""
	password.value = ""
	error.value = ""
	load()
})
</script>
