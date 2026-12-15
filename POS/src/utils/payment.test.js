import { describe, expect, it } from "vitest"
import { cashAfterRedemption } from "./payment"

describe("cashAfterRedemption", () => {
	it.each([
		["points cover the whole invoice", 12, 12, 0, 0],
		["points cover part of it", 12, 12, 7, 7],
		["a larger note keeps its change", 50, 36, 26, 50],
		["a larger note with nothing left to pay", 50, 36, 0, 0],
		["part cash that still fits", 5, 12, 7, 5],
		["part cash above the new due", 5, 12, 3, 3],
	])("%s", (_name, cash, oldDue, newDue, expected) => {
		expect(cashAfterRedemption(cash, oldDue, newDue)).toBe(expected)
	})
})
