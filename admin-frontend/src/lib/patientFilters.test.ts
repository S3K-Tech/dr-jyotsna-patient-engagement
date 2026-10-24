import { describe, expect, it } from "vitest";
import {
  EMPTY_FILTERS,
  activeChips,
  activeFilterCount,
  ageText,
  apiParams,
  filtersFromParams,
  filtersToParams,
  pageFromParams,
  pageRange,
  validateFilters,
} from "./patientFilters";

describe("patient filters", () => {
  it("round-trips filters, search and page through the URL", () => {
    const filters = { ...EMPTY_FILTERS, age_min: "18", age_max: "40", gender: "female", city: "Pune", opt_in: "missing" };
    const params = filtersToParams(filters, " asha ", 3);
    expect(params.toString()).toBe("search=asha&opt_in=missing&gender=female&city=Pune&age_min=18&age_max=40&page=3");
    expect(filtersFromParams(params)).toEqual(filters);
    expect(pageFromParams(params)).toBe(3);
  });

  it("sends limit and offset so filtering covers every page on the server", () => {
    const params = apiParams({ ...EMPTY_FILTERS, city: "Pune" }, "", 3);
    expect(params.get("city")).toBe("Pune");
    expect(params.get("limit")).toBe("50");
    expect(params.get("offset")).toBe("100");
    expect(params.has("page")).toBe(false);
  });

  it("drops an age range when only patients without an age are requested", () => {
    const params = filtersToParams({ ...EMPTY_FILTERS, age_unknown: true, age_min: "10" });
    expect(params.toString()).toBe("age_unknown=true");
    expect(filtersFromParams(new URLSearchParams("age_unknown=true&age_min=5"))).toMatchObject({ age_min: "", age_unknown: true });
  });

  it("rejects impossible age ranges", () => {
    expect(validateFilters({ ...EMPTY_FILTERS, age_min: "50", age_max: "20" })).toMatch(/greater than/);
    expect(validateFilters({ ...EMPTY_FILTERS, age_min: "4.5" })).toMatch(/whole numbers/);
    expect(validateFilters({ ...EMPTY_FILTERS, age_max: "131" })).toMatch(/whole numbers/);
    expect(validateFilters({ ...EMPTY_FILTERS, age_min: "0", age_max: "130" })).toBe("");
  });

  it("counts and labels active filters", () => {
    expect(activeFilterCount(EMPTY_FILTERS)).toBe(0);
    const filters = { ...EMPTY_FILTERS, age_min: "60", gender: "unknown", city: "unknown", opt_in: "opted_in" };
    expect(activeChips(filters).map((chip) => chip.label)).toEqual([
      "Age: 60 or older",
      "Gender: Not recorded",
      "City: Not recorded",
      "WhatsApp: Opted in",
    ]);
    expect(activeFilterCount(filters)).toBe(4);
  });

  it("does not filter by preference or active status, even from an old link", () => {
    const filters = filtersFromParams(new URLSearchParams("segment=general_ent&status=inactive&gender=male"));
    expect(filters).not.toHaveProperty("status");
    expect(filtersToParams(filters).toString()).toBe("gender=male");
    expect(activeFilterCount(filters)).toBe(1);
  });

  it("ignores page numbers that are not positive integers", () => {
    expect(pageFromParams(new URLSearchParams("page=0"))).toBe(1);
    expect(pageFromParams(new URLSearchParams("page=abc"))).toBe(1);
    expect(pageFromParams(new URLSearchParams("page=2.5"))).toBe(1);
  });

  it("works out the visible range for large lists", () => {
    expect(pageRange(1, 14437)).toEqual({ first: 1, last: 50, pages: 289 });
    expect(pageRange(289, 14437)).toEqual({ first: 14401, last: 14437, pages: 289 });
    expect(pageRange(1, 0)).toEqual({ first: 0, last: 0, pages: 1 });
  });
});

describe("age display", () => {
  it("shows the recorded age with its date and never a birth date", () => {
    expect(ageText({ age: 34, age_recorded_on: "2026-10-23" })).toBe("34 years (as of 23 Oct 2026)");
    expect(ageText({ age: 1, age_recorded_on: null })).toBe("1 year");
    expect(ageText({ age: 0, age_recorded_on: null })).toBe("0 years");
    expect(ageText({ age: null, age_recorded_on: null })).toBeNull();
  });
});
