/**
 * The branch a kitchen screen shows.
 *
 * The server says which branches this user may open (KDS Settings). One branch opens by
 * itself; with several, the screen remembers the last one picked on this device.
 */
import { computed, onUnmounted, ref } from "vue"
import { call } from "frappe-ui"
import { useRoute, useRouter } from "vue-router"

const KEY = "kds_branch"
const RETRY_MS = 5000

function remembered() {
	try { return localStorage.getItem(KEY) || "" } catch { return "" }
}
function remember(branch) {
	try { branch ? localStorage.setItem(KEY, branch) : localStorage.removeItem(KEY) } catch { /* storage blocked */ }
}

export function useKitchenBranch({ allowAll = false } = {}) {
	const route = useRoute()
	const router = useRouter()
	const branches = ref([])
	const selectedBranch = ref("")
	const branchesLoaded = ref(false)
	let retry = null
	let gone = false

	function show(branch) {
		selectedBranch.value = branch
		router.replace({ query: branch ? { branch } : {} })
	}

	async function loadBranches() {
		try {
			branches.value = (await call("ecs_posnext.ecs_posnext.api.kds.get_kitchen_branches")) || []
			branchesLoaded.value = true
		} catch (e) {
			// A kitchen screen runs unattended: keep trying until the server is back
			console.error("Failed to load branches", e)
			if (!gone) retry = setTimeout(loadBranches, RETRY_MS)
			return
		}
		const known = [route.query.branch, allowAll ? "" : remembered()].find((b) => b && branches.value.includes(b))
		const pick = known || (branches.value.length === 1 ? branches.value[0] : "")
		if (pick) show(pick)
		else if (route.query.branch) show("")
	}

	function selectBranch(branch) { remember(branch); show(branch) }
	function clearBranch() { remember(""); show("") }

	const canChangeBranch = computed(() => branches.value.length > 1)
	const noBranch = computed(() => branchesLoaded.value && !branches.value.length)

	onUnmounted(() => { gone = true; clearTimeout(retry) })
	return { branches, selectedBranch, canChangeBranch, noBranch, loadBranches, selectBranch, clearBranch }
}
