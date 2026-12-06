<template>
  <Dialog v-model="open" :options="{ title: __('Open POS Shift'), size: 'xl' }">
    <template #body-content>
      <div class="flex flex-col gap-6">
        <!-- Step 1: Select POS Profile -->
        <div v-if="step === 1" class="flex flex-col gap-4">
          <!-- Shift handover: open shifts another cashier holds on my POS Profiles -->
          <div v-if="takeoverShifts.length > 0">
            <label class="block text-sm font-medium text-gray-700 mb-2 text-start">
              {{ __('Take Over an Open Shift') }}
            </label>
            <div class="grid grid-cols-1 gap-3">
              <div
                v-for="shift in takeoverShifts"
                :key="shift.name"
                class="p-4 border border-amber-200 bg-amber-50 rounded-lg"
              >
               <div class="flex items-center justify-between gap-3">
                <div class="text-start min-w-0">
                  <h3 class="font-medium text-gray-900 truncate">{{ shift.pos_profile }}</h3>
                  <p class="text-xs text-gray-600 mt-1">
                    {{ __('With: {0}', [shift.current_cashier_name]) }}
                    <span v-if="shift.opened_by !== shift.current_cashier"> · {{ __('Opened by: {0}', [shift.opened_by_name]) }}</span>
                  </p>
                  <p class="text-xs text-gray-500">{{ formatDateTime(shift.period_start_date) }} · {{ shift.name }}</p>
                </div>
                <Button
                  v-if="cashTarget !== shift.name"
                  variant="solid"
                  theme="blue"
                  :disabled="!!takingOver"
                  @click="startTakeover(shift)"
                >
                  {{ __('Take Over') }}
                </Button>
               </div>

               <!-- Drawer cash: confirm what the previous cashier declared, or count it -->
               <div v-if="cashTarget === shift.name" class="mt-3 pt-3 border-t border-amber-200 text-start">
                 <template v-if="shift.declared_cash !== null && shift.declared_cash !== undefined && !cashMismatch">
                   <p class="text-sm text-gray-800">
                     {{ __('{0} said the drawer has', [shift.current_cashier_name]) }}
                     <span class="font-bold text-lg" dir="ltr">{{ formatCurrency(shift.declared_cash) }}</span>
                   </p>
                   <p class="text-sm font-medium text-gray-900 mt-1">{{ __('Does the drawer have this amount?') }}</p>
                   <div class="flex gap-2 mt-3">
                     <Button
                       variant="solid"
                       theme="green"
                       :loading="takingOver === shift.name"
                       :disabled="!!takingOver"
                       @click="takeOverShift(shift, { cash_confirmed: 1 })"
                     >
                       {{ __('Yes, it matches') }}
                     </Button>
                     <Button variant="subtle" theme="red" :disabled="!!takingOver" @click="cashMismatch = true">
                       {{ __('No') }}
                     </Button>
                     <Button variant="ghost" :disabled="!!takingOver" @click="cashTarget = null">
                       {{ __('Cancel') }}
                     </Button>
                   </div>
                 </template>
                 <template v-else>
                   <p v-if="shift.declared_cash === null || shift.declared_cash === undefined" class="text-sm text-gray-800">
                     {{ __('{0} did not declare the cash. Count the drawer:', [shift.current_cashier_name]) }}
                   </p>
                   <p v-else class="text-sm text-gray-800">
                     {{ __('{0} said {1}. How much is actually in the drawer?', [shift.current_cashier_name, formatCurrency(shift.declared_cash)]) }}
                   </p>
                   <div class="flex gap-2 mt-3 items-center">
                     <div class="w-40">
                       <Input v-model="countedCash" type="number" min="0" step="0.01" placeholder="0.00" />
                     </div>
                     <Button
                       variant="solid"
                       theme="blue"
                       :loading="takingOver === shift.name"
                       :disabled="!!takingOver || countedCash === '' || countedCash === null"
                       @click="takeOverShift(shift, { counted_cash: countedCash })"
                     >
                       {{ __('Take Over') }}
                     </Button>
                     <Button variant="ghost" :disabled="!!takingOver" @click="cashTarget = null">
                       {{ __('Cancel') }}
                     </Button>
                   </div>
                 </template>
               </div>
              </div>
            </div>
            <div v-if="takeoverError" class="rounded-md bg-red-50 p-3 mt-3">
              <p class="text-sm text-red-800">{{ takeoverError }}</p>
            </div>
            <div class="flex items-center gap-2 mt-4 text-xs text-gray-400">
              <div class="flex-1 border-t border-gray-200"></div>
              {{ __('or open a new shift') }}
              <div class="flex-1 border-t border-gray-200"></div>
            </div>
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2 text-start">
              {{ __('Select POS Profile') }}
            </label>
            <div v-if="profilesResource.loading" class="text-center py-4">
              <div class="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
            </div>
            <div v-else-if="profilesResource.data && profilesResource.data.length > 0" class="grid grid-cols-1 gap-3">
              <div
                v-for="profile in profilesResource.data"
                :key="profile.name"
                @click="selectPosProfile(profile)"
                :class="[
                  'p-4 border rounded-lg cursor-pointer transition-all',
                  selectedProfile?.name === profile.name
                    ? 'border-blue-500 bg-blue-50 ring-2 ring-blue-500'
                    : 'border-gray-200 hover:border-blue-300 hover:bg-gray-50'
                ]"
              >
                <div class="flex justify-between items-start">
                  <div class="text-start">
                    <h3 class="font-medium text-gray-900">{{ profile.name }}</h3>
                    <p class="text-sm text-gray-500 mt-1">{{ profile.company }}</p>
                  </div>
                  <span class="text-xs text-gray-500 bg-gray-100 px-2 py-1 rounded">
                    {{ profile.currency }}
                  </span>
                </div>
              </div>
            </div>
            <div v-else class="text-center py-8 text-gray-500">
              <p>{{ __('No POS Profiles available. Please contact your administrator.') }}</p>
            </div>
          </div>

          <div v-if="profilesResource.error" class="rounded-md bg-red-50 p-4">
            <p class="text-sm text-red-800">{{ profilesResource.error }}</p>
          </div>
        </div>

        <!-- Step 2: Enter Opening Balances -->
        <div v-if="step === 2" class="flex flex-col gap-4">
          <div class="mb-4">
            <div class="flex items-center justify-between">
              <div class="text-start">
                <h3 class="font-medium text-gray-900">{{ selectedProfile?.name }}</h3>
                <p class="text-sm text-gray-500">{{ selectedProfile?.company }}</p>
              </div>
              <Button variant="subtle" @click="step = 1">{{ __('Change Profile') }}</Button>
            </div>
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-3 text-start">
              {{ __('Opening Balance (Optional)') }}
            </label>

            <div v-if="dialogDataResource.loading" class="text-center py-4">
              <div class="inline-block animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600"></div>
            </div>

            <div v-else-if="paymentMethods.length > 0" class="flex flex-col gap-3">
              <div
                v-for="method in paymentMethods"
                :key="method.name"
                class="flex items-center gap-3 p-3 border rounded-lg"
              >
                <div class="flex-1 text-start">
                  <label class="text-sm font-medium text-gray-700">
                    {{ method.mode_of_payment }}
                  </label>
                </div>
                <div class="w-32">
                  <Input
                    v-model="openingBalances[method.mode_of_payment]"
                    type="number"
                    placeholder="0.00"
                    step="0.01"
                    min="0"
                  />
                </div>
              </div>
            </div>

            <div v-else class="text-center py-4 text-gray-500">
              <p class="text-sm">{{ __('No payment methods configured for this POS Profile') }}</p>
            </div>
          </div>

          <div v-if="dialogDataResource.error" class="rounded-md bg-red-50 p-4">
            <p class="text-sm text-red-800">{{ dialogDataResource.error }}</p>
          </div>

          <div v-if="createShiftResource.error" class="rounded-md bg-red-50 p-4">
            <p class="text-sm text-red-800">{{ createShiftResource.error }}</p>
          </div>
        </div>

        <!-- Step 3: Resume or Open New -->
        <div v-if="step === 3" class="flex flex-col gap-4">
          <div class="text-center">
            <div class="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-blue-100 mb-4">
              <svg class="h-6 w-6 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <h3 class="text-lg font-medium text-gray-900 mb-2">{{ __('Existing Shift Found') }}</h3>
            <p class="text-sm text-gray-500 mb-6">
              {{ __('You have an open shift. Would you like to resume it or close it and open a new one?') }}
            </p>

            <div v-if="existingShift" class="bg-gray-50 rounded-lg p-4 mb-6">
              <div class="text-sm text-gray-600">
                  <TranslatedHTML
                    :tag="'p'"
                    :inner="__('&lt;strong&gt;POS Profile:&lt;/strong&gt; {0}', [existingShift.pos_profile?.name])"
                  />
                  <div class="h-2"></div>
                  <TranslatedHTML
                    :tag="'p'"
                    :inner="__('&lt;strong&gt;Opened:&lt;/strong&gt; {0}', [formatDateTime(existingShift.pos_opening_shift?.period_start_date)])"
                  />
                  <template v-if="existingShift.opened_by_name">
                    <div class="h-2"></div>
                    <TranslatedHTML
                      :tag="'p'"
                      :inner="__('&lt;strong&gt;Opened by:&lt;/strong&gt; {0}', [existingShift.opened_by_name])"
                    />
                  </template>
              </div>
            </div>

            <div class="flex gap-3 justify-center">
              <Button variant="solid" theme="blue" @click="resumeShift">
                {{ __('Resume Shift') }}
              </Button>
              <Button
                variant="subtle"
                theme="gray"
                @click="closeAndOpenNew"
                :disabled="closingExistingShift"
              >
                {{ __('Close & Open New') }}
              </Button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <template #actions>
      <div class="flex justify-between w-full">
        <Button v-if="step > 1 && step !== 3" variant="subtle" @click="step--">
          {{ __('Back') }}
        </Button>
        <div v-else></div>

        <div class="flex gap-2">
          <Button variant="subtle" @click="closeDialog('cancelled')" :disabled="createShiftResource.loading">
            {{ __('Cancel') }}
          </Button>
          <Button
            v-if="step === 1"
            variant="solid"
            theme="blue"
            @click="nextStep"
            :disabled="!selectedProfile"
          >
            {{ __('Next') }}
          </Button>
          <Button
            v-if="step === 2"
            variant="solid"
            theme="blue"
            @click="openShift"
            :loading="createShiftResource.loading"
          >
            {{ __('Open Shift') }}
          </Button>
        </div>
      </div>
    </template>
  </Dialog>

  <ShiftClosingDialog
    v-if="existingShift"
    v-model="showClosingDialog"
    :opening-shift="existingShift?.pos_opening_shift?.name"
    @shift-closed="handleExistingShiftClosed"
  />
</template>

<script setup>
import { Button, Dialog, Input } from "frappe-ui"
import { createResource } from "frappe-ui"
import { computed, ref, watch } from "vue"
import { useShift } from "../composables/useShift"
import { useFormatters } from "../composables/useFormatters"
import ShiftClosingDialog from "./ShiftClosingDialog.vue"
import TranslatedHTML from "./common/TranslatedHTML.vue"

const props = defineProps({
	modelValue: Boolean,
})

const emit = defineEmits(["update:modelValue", "shift-opened", "dialog-closed"])

const open = computed({
	get: () => props.modelValue,
	set: (value) => emit("update:modelValue", value),
})

const { createOpeningShift, getOpeningDialogData, checkOpeningShift } =
	useShift()
const { formatDateTime, formatCurrency } = useFormatters()

const step = ref(1)
const selectedProfile = ref(null)
const openingBalances = ref({})
const existingShift = ref(null)
const showClosingDialog = ref(false)
const closingExistingShift = ref(false)
const restartProfileName = ref(null)
const takeoverShifts = ref([])
const takingOver = ref(null)
const takeoverError = ref("")
// Take-over cash check: which shift's card is asking, and the incoming cashier's answer
const cashTarget = ref(null)
const cashMismatch = ref(false)
const countedCash = ref("")

// Get POS Profiles
const profilesResource = createResource({
	url: "ecs_posnext.api.pos_profile.get_pos_profiles",
	auto: false,
})

// Get dialog data (payment methods)
const dialogDataResource = createResource({
	url: "ecs_posnext.api.shifts.get_opening_dialog_data",
	auto: false,
})

// Open shifts another cashier holds on this user's POS Profiles (shift handover)
const takeoverResource = createResource({
	url: "ecs_posnext.api.shifts.get_takeover_shifts",
	auto: false,
})

const takeOverResource = createResource({
	url: "ecs_posnext.api.shifts.take_over_shift",
	auto: false,
})

// Create shift resource
const createShiftResource = createOpeningShift

// Computed payment methods for selected profile
const paymentMethods = computed(() => {
	if (!dialogDataResource.data || !selectedProfile.value) return []

	return (dialogDataResource.data.payments_method || []).filter(
		(method) => method.parent === selectedProfile.value.name,
	)
})

// Watch dialog open state
// Use { immediate: true } to ensure initDialog runs even when
// the component mounts with open already true (e.g., after logout with dialog open)
watch(
	open,
	(isOpen) => {
		if (isOpen) {
			initDialog()
		} else {
			resetDialog()
		}
	},
	{ immediate: true },
)

watch(showClosingDialog, (isOpen) => {
	closingExistingShift.value = isOpen
	if (!isOpen && existingShift.value) {
		restartProfileName.value = null
	}
})

async function initDialog() {
	step.value = 1
	selectedProfile.value = null
	existingShift.value = null
	openingBalances.value = {}
	dialogDataResource.reset()

	try {
		// Await profile fetch to ensure data is loaded before proceeding
		await profilesResource.fetch()

		// Check if user already has an open shift
		const checkResult = await checkOpeningShift.fetch()
		if (checkResult) {
			existingShift.value = checkResult
			step.value = 3
		} else {
			await loadTakeoverShifts()
		}
	} catch (error) {
		console.error("Error initializing shift dialog:", error)
		// Error will be displayed via profilesResource.error in the UI
	}
}

async function loadTakeoverShifts() {
	takeoverError.value = ""
	try {
		takeoverShifts.value = (await takeoverResource.fetch()) || []
	} catch (error) {
		console.error("Error loading shifts to take over:", error)
		takeoverShifts.value = []
	}
}

function startTakeover(shift) {
	cashTarget.value = shift.name
	cashMismatch.value = false
	countedCash.value = ""
	takeoverError.value = ""
}

async function takeOverShift(shift, cash = {}) {
	takingOver.value = shift.name
	takeoverError.value = ""
	try {
		await takeOverResource.submit({ pos_opening_shift: shift.name, ...cash })
		// Load the shift into the POS state (and offline cache) like a resumed shift
		await checkOpeningShift.fetch()
		emit("shift-opened")
		closeDialog("taken-over")
	} catch (error) {
		console.error("Error taking over shift:", error)
		takeoverError.value =
			error?.messages?.[0] || error?.message || __("Could not take over the shift")
		await loadTakeoverShifts()
	} finally {
		takingOver.value = null
	}
}

function resetDialog() {
	cashTarget.value = null
	cashMismatch.value = false
	countedCash.value = ""
	takeoverShifts.value = []
	takingOver.value = null
	takeoverError.value = ""
	step.value = 1
	selectedProfile.value = null
	openingBalances.value = {}
	existingShift.value = null
	profilesResource.reset()
	dialogDataResource.reset()
	createShiftResource.reset()
}

function selectPosProfile(profile) {
	selectedProfile.value = profile
}

async function nextStep() {
	if (step.value === 1 && selectedProfile.value) {
		await dialogDataResource.fetch()
		step.value = 2
	}
}

async function openShift() {
	if (!selectedProfile.value) return

	// Prepare balance details
	const balance_details = paymentMethods.value.map((method) => ({
		mode_of_payment: method.mode_of_payment,
		opening_amount: Number.parseFloat(
			openingBalances.value[method.mode_of_payment] || 0,
		),
	}))

	try {
		await createShiftResource.submit({
			pos_profile: selectedProfile.value.name,
			company: selectedProfile.value.company,
			balance_details,
		})

		emit("shift-opened")
		closeDialog("shift-opened")
	} catch (error) {
		console.error("Error opening shift:", error)
	}
}

function resumeShift() {
	emit("shift-opened")
	closeDialog("resumed")
}

function closeAndOpenNew() {
	if (!existingShift.value?.pos_opening_shift?.name) {
		return
	}

	restartProfileName.value = existingShift.value.pos_profile?.name || null
	showClosingDialog.value = true
}

function closeDialog(reason) {
	open.value = false
	emit("dialog-closed", { reason })
}

async function handleExistingShiftClosed() {
	showClosingDialog.value = false
	const profileToRestore = restartProfileName.value
	restartProfileName.value = null
	existingShift.value = null
	step.value = 1
	openingBalances.value = {}

	await checkOpeningShift.fetch()

	if (!profilesResource.data || profilesResource.data.length === 0) {
		await profilesResource.fetch()
	}

	if (profileToRestore) {
		const matchedProfile = profilesResource.data?.find(
			(profile) => profile.name === profileToRestore,
		)

		if (matchedProfile) {
			selectedProfile.value = matchedProfile
			await dialogDataResource.fetch()
			step.value = 2
		}
	}
}
</script>
