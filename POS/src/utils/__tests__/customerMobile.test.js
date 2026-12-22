import { describe, expect, it } from "vitest"
import { findMobileProblem, normalizeMobile } from "../customerMobile"

describe("customer mobile", () => {
	it("treats every way of writing a number as one", () => {
		for (const v of ["01012345678", "+20-01012345678", "+20-1012345678", "201012345678", "00201012345678", "+20-201012345678", "٠١٠١٢٣٤٥٦٧٨"]) {
			expect(normalizeMobile(v)).toBe("01012345678")
		}
	})

	it("refuses fewer than 11 digits and allows empty", () => {
		expect(findMobileProblem("+20-0101234567")).toEqual({ type: "short" })
		expect(findMobileProblem("1")).toEqual({ type: "short" })
		expect(findMobileProblem("")).toBeNull()
		expect(findMobileProblem("+966-512345678")).toBeNull()
	})

	it("finds a duplicate in the cached customers", () => {
		const customer = { name: "A", mobile_no: "+20-01012345678" }
		expect(findMobileProblem("01012345678", [customer])).toEqual({ type: "duplicate", customer })
		expect(findMobileProblem("01012345679", [customer])).toBeNull()
	})
})
