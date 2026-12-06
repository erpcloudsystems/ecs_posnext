/**
 * Branch scope for realtime alerts (sounds, alarms).
 *
 * Realtime events are broadcast to every connected screen, so each listener decides
 * whether an event is for it. A branch's screens must never chime or alarm for
 * another branch; the Call Center watches every branch by design.
 */
import { shiftState } from "@/composables/useShift"

/** This POS device watches all branches: a Call Center profile, or no open shift yet
 * (nothing to scope by — e.g. a manager screen without a shift). */
export function deviceWatchesAllBranches() {
	const profile = shiftState.value?.pos_profile
	if (!profile?.name) return true
	return profile.name.toLowerCase().includes("call center")
}

/** The event belongs to this POS device's branch (the open profile's branch). An event
 * without a branch is not for a branch device: it can't be matched, so it stays silent. */
export function isForThisDevice(data) {
	if (deviceWatchesAllBranches()) return true
	const mine = shiftState.value?.pos_profile?.branch
	if (!mine) return true
	return !!data?.branch && data.branch === mine
}

/** KDS screens pick a branch: the event is that branch's. */
export function isForBranch(data, branch) {
	if (!branch) return true
	return !!data?.branch && data.branch === branch
}

/** KDS screens: an event that names another branch is not even worth a refresh. */
export function isOtherBranch(data, branch) {
	return !!(branch && data?.branch && data.branch !== branch)
}
