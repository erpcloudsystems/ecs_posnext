import { describe, expect, it } from "vitest"
import { daysInMonth, getBirthdayError, joinBirthday } from "../customerBirthday"

describe("customer birthday", () => {
	it("needs both the day and the month", () => {
		expect(getBirthdayError("", "")).toBe("تاريخ ميلاد العميل مطلوب: اختار اليوم والشهر.")
		expect(getBirthdayError("05", "")).not.toBeNull()
		expect(getBirthdayError("", "03")).not.toBeNull()
		expect(getBirthdayError("05", "03")).toBeNull()
	})

	it("is stored as DD-MM", () => {
		expect(joinBirthday("05", "03")).toBe("05-03")
		expect(joinBirthday("05", "")).toBe("")
	})

	it("offers only the days the month has", () => {
		expect(daysInMonth("")).toHaveLength(31)
		expect(daysInMonth("02")).toHaveLength(29)
		expect(daysInMonth("04").at(-1)).toBe("30")
	})
})
