<template>
	<Dialog
		v-model="show"
		:options="{ title: __(`Customer's Last Craftsman`), size: 'md' }"
	>
		<template #body-content>
			<div class="flex flex-col gap-3">
				<label for="last-craftsman-mobile" class="block text-start text-sm font-medium text-gray-700">
					{{ __('Customer Mobile Number') }}
				</label>
				<div class="flex gap-2">
					<input
						id="last-craftsman-mobile"
						ref="mobileInput"
						v-model="mobileNo"
						type="tel"
						inputmode="tel"
						dir="ltr"
						autocomplete="off"
						placeholder="01xxxxxxxxx"
						class="flex-1 min-w-0 h-11 px-3 border border-gray-300 rounded-lg text-base text-start focus:outline-none focus:ring-2 focus:ring-blue-500"
						@keydown.enter.prevent="search"
					/>
					<Button variant="solid" size="lg" :loading="loading" :disabled="!mobileNo.trim()" @click="search">
						{{ __('Search') }}
					</Button>
				</div>

				<div
					v-if="error"
					class="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700 text-start"
				>
					{{ error }}
				</div>

				<template v-else-if="result">
					<!-- Date and craftsman name(s) only: nothing else from the invoices is shown -->
					<div v-if="result.visits.length" class="flex flex-col gap-2">
						<p class="text-xs font-medium text-gray-500 text-start">{{ __('Last Visits') }}</p>
						<div
							v-for="(visit, index) in result.visits"
							:key="index"
							:class="[
								'flex items-center justify-between gap-3 rounded-lg border p-3',
								index === 0 ? 'bg-teal-50 border-teal-200' : 'bg-white border-gray-200'
							]"
						>
							<div class="min-w-0 text-start">
								<p
									v-for="name in visit.craftsmen"
									:key="name"
									:class="['font-bold text-gray-900', index === 0 ? 'text-lg' : 'text-base']"
								>
									{{ name }}
								</p>
								<p v-if="index === 0" class="text-xs font-medium text-teal-700">{{ __('Last Visit') }}</p>
							</div>
							<span class="flex-shrink-0 text-sm font-semibold text-gray-600" dir="ltr">
								{{ formatVisitDate(visit.date) }}
							</span>
						</div>
					</div>
					<div
						v-else
						class="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800 text-start"
					>
						{{
							result.customer_found
								? __('This customer has no invoices with a craftsman')
								: __('No customer is registered with this number')
						}}
					</div>
				</template>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
/**
 * LastCraftsmanDialog - who served a customer on their latest visits.
 *
 * The cashier types the customer's mobile number; the server returns the
 * customer's last 5 visits with a craftsman, each with its date and the
 * craftsman name(s) only.
 */
import { call } from "@/utils/apiWrapper"
import { parseError } from "@/utils/errorHandler"
import { Button, Dialog } from "frappe-ui"
import { computed, nextTick, ref, watch } from "vue"

const props = defineProps({
	modelValue: Boolean,
})

const emit = defineEmits(["update:modelValue"])

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const mobileNo = ref("")
const result = ref(null)
const error = ref("")
const loading = ref(false)
const mobileInput = ref(null)

// "2026-10-21" -> "21/10/2026", the way dates are written in the branches
function formatVisitDate(date) {
	const [year, month, day] = String(date || "").split("-")
	return day && month && year ? `${day}/${month}/${year}` : date
}

async function search() {
	if (loading.value || !mobileNo.value.trim()) return

	loading.value = true
	error.value = ""
	result.value = null
	try {
		result.value = await call("ecs_posnext.api.craftsmen.get_last_craftsman", {
			mobile_no: mobileNo.value.trim(),
		})
	} catch (err) {
		error.value = parseError(err).message
	} finally {
		loading.value = false
	}
}

// A result belongs to the number it was searched for: clear it once the
// number is edited, so it is never read against a different customer
watch(mobileNo, () => {
	result.value = null
	error.value = ""
})

// Start clean on every open, with the cursor in the number field
watch(
	() => props.modelValue,
	(isOpen) => {
		if (!isOpen) return
		mobileNo.value = ""
		result.value = null
		error.value = ""
		nextTick(() => setTimeout(() => mobileInput.value?.focus(), 50))
	},
)
</script>
