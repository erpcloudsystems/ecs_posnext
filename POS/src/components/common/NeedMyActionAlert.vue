<!-- An open dialog switches the pointer off outside itself, and a click there closes it: the alert
     stays clickable above it and keeps its own clicks to itself. -->
<template>
  <Teleport to="body">
  <div
    v-if="alert && route.meta.alerts"
    class="pointer-events-auto fixed top-24 left-1/2 z-[2147483000] w-[min(92vw,560px)] -translate-x-1/2 rounded-xl border-2 border-red-500 bg-white shadow-2xl"
    role="alert"
    @pointerdown.stop
    @focusin.stop
  >
    <div class="flex items-start gap-3 p-4">
      <div class="mt-1.5 h-3 w-3 shrink-0 animate-pulse rounded-full bg-red-500"></div>
      <div class="flex-1">
        <p class="text-lg font-bold text-red-700">{{ title }}</p>
        <p class="mt-1 text-sm text-gray-700">{{ detail }}</p>
        <div class="mt-3 flex gap-2">
          <button
            class="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
            @click="openPage"
          >
            {{ __("Open Need My Action") }}
          </button>
          <button
            class="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
            @click="dismissActionAlert"
          >
            {{ __("Dismiss") }}
          </button>
        </div>
      </div>
    </div>
  </div>
  </Teleport>
</template>

<script setup>
import { computed, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import { useRealtimeOrders } from "@/composables/useRealtimeOrders"

const route = useRoute()
const router = useRouter()
const { actionAlert: alert, dismissActionAlert, playNewOrderSound } = useRealtimeOrders()

// One that comes while another screen is open waits, silent, until the user is back on one of these
watch(() => alert.value?.at, (at) => {
  if (at && route.meta.alerts) playNewOrderSound()
})

const title = computed(() => {
  const kind = alert.value?.kind
  if (kind === "return" || kind === "branch_return") return __("A return request needs your approval")
  if (kind === "failed") return __("A delivery failed and needs your action")
  if (kind === "coupon") return __("A coupon request needs your approval")
  if (kind === "customer") return __("A customer request needs your approval")
  if (kind === "reject") return __("An order was rejected and needs your action")
  if (kind === "return_to_action") return __("An order was returned to Need My Action")
  return __("A new order needs your action")
})

const detail = computed(() => {
  const a = alert.value
  if (!a) return ""
  const isPerson = a.kind === "coupon" || a.kind === "customer"
  const parts = [a.invoice ? (isPerson ? a.invoice : __("Order {0}", [a.invoice])) : ""]
  if (a.count > 1) parts.push(__("{0} new alerts", [a.count]))
  return parts.filter(Boolean).join(" · ")
})

function openPage() {
  dismissActionAlert()
  router.push("/need-my-action").catch(() => {})
}
</script>
