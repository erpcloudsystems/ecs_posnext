import { shiftState } from "@/composables/useShift"
import { userResource } from "@/data/user"
import { useBootstrapStore } from "@/stores/bootstrap"
import { createRouter, createWebHistory } from "vue-router"
import { session } from "./data/session"

// `alerts`: the screens the Call Center works on. The Need My Action alert shows and
// sounds only there. Need My Action itself has a sound and a message of its own.
const routes = [
	{
		path: "/",
		name: "POSSale",
		component: () => import("@/pages/POSSale.vue"),
		meta: { alerts: true },
	},
	{
		name: "Login",
		path: "/account/login",
		component: () => import("@/pages/Login.vue"),
	},
	// The Item Manager page was replaced by the Product Editor: old links open it there
	{
		path: "/item-manager/:itemId?",
		redirect: (to) => ({ name: "NewProductEditor", params: to.params }),
	},
	{
		name: "NewProductEditor",
		path: "/product-editor/:itemId?",
		component: () => import("@/pages/NewProductEditor.vue"),
		meta: { feature: "product_editor" },
	},
	{
		name: "AllOrders",
		path: "/all-orders",
		component: () => import("@/pages/AllOrders.vue"),
		meta: { alerts: true },
	},
	{
		name: "CompleteOrders",
		path: "/complete-orders",
		component: () => import("@/pages/CompleteOrders.vue"),
	},
	{
		name: "ReturnOrders",
		path: "/return-orders",
		component: () => import("@/pages/ReturnOrders.vue"),
		meta: { feature: "return_orders" },
	},
	{
		name: "NeedMyAction",
		path: "/need-my-action",
		component: () => import("@/pages/NeedMyAction.vue"),
		meta: { feature: "need_my_action" },
	},
	{
		name: "Complaints",
		path: "/complaints",
		component: () => import("@/pages/Complaints.vue"),
		meta: { alerts: true },
	},
	{
		name: "Dispatcher",
		path: "/dispatcher",
		component: () => import("@/pages/Dispatcher.vue"),
	},
	{
		name: "LiveOrders",
		path: "/live-orders",
		component: () => import("@/pages/LiveOrders.vue"),
	},
	{
		name: "KDSStations",
		path: "/kds/stations",
		component: () => import("@/pages/KDSStations.vue"),
	},
	{
		name: "KDSAssembly",
		path: "/kds/assembly",
		component: () => import("@/pages/KDSAssembly.vue"),
	},
	{
		name: "KDSStation",
		path: "/kds/station/:station",
		component: () => import("@/pages/KDSStation.vue"),
	},
	{
		name: "KitchenTotals",
		path: "/kds/totals",
		component: () => import("@/pages/KitchenTotals.vue"),
	},
	// Catch-all route
	{
		path: "/:pathMatch(.*)*",
		redirect: "/",
	},
]

const router = createRouter({
	history: createWebHistory("/pos"),
	routes,
})

router.beforeEach((to, from, next) => {
	// Check authentication status (session.user is already set in main.js before app mount)
	const isLoggedIn = session.isLoggedIn

	// Only log during development
	if (import.meta.env.DEV) {
		console.log(
			`[Router] ${to.name} (from: ${from.name || "initial"}), auth: ${isLoggedIn}`,
		)
	}

	// Redirect logic
	if (to.name === "Login" && isLoggedIn) {
		next({ name: "POSSale" })
	} else if (to.name !== "Login" && !isLoggedIn) {
		next({ name: "Login" })
	} else {
		next()
	}
})

// Who opens a page is set in POS Feature Access. The server checks it again on every call.
router.beforeEach(async (to) => {
	if (to.name === "Login" || !session.isLoggedIn) return true
	const bootstrap = useBootstrapStore()
	// Another user signed in without a reload: what was loaded belongs to the previous one
	if (navigator.onLine) await bootstrap.loadForCurrentUser()
	if (to.meta.feature && bootstrap.loaded && !bootstrap.hasFeature(to.meta.feature)) return { name: "POSSale" }
	return true
})

export default router
