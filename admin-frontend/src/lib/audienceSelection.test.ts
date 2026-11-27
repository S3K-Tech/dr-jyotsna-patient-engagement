import { describe, expect, it } from "vitest";
import {
  EMPTY_FILTERS,
  deselectAll,
  isSelected,
  selectAllMatching,
  selectionPayload,
  togglePatient,
  uniqueIds,
} from "./audienceSelection";

const pageOne = ["p1", "p2"];
const pageTwo = ["p3", "p4"];

describe("campaign recipient selection", () => {
  it("selects every matching patient across pages without storing their ids", () => {
    const selection = selectAllMatching();
    expect(selection).toEqual({ mode: "matching", excludedIds: [] });
    expect([...pageOne, ...pageTwo].every((id) => isSelected(selection, id))).toBe(true);
    expect(selectionPayload(selection, EMPTY_FILTERS).patient_ids).toEqual([]);
  });

  it("keeps manual choices when the visible page changes", () => {
    const afterFirstPage = pageOne.reduce((selection, id) => togglePatient(selection, id), deselectAll());
    expect(pageOne.every((id) => isSelected(afterFirstPage, id))).toBe(true);
    expect(pageTwo.some((id) => isSelected(afterFirstPage, id))).toBe(false);
    const afterSecondPage = pageTwo.reduce((selection, id) => togglePatient(selection, id), afterFirstPage);
    expect([...pageOne, ...pageTwo].every((id) => isSelected(afterSecondPage, id))).toBe(true);
    expect(afterSecondPage).toEqual({ mode: "manual", ids: ["p1", "p2", "p3", "p4"] });
  });

  it("clears every selection", () => {
    const selection = togglePatient(selectAllMatching(), "p3");
    expect(isSelected(selection, "p3")).toBe(false);
    expect(deselectAll()).toEqual({ mode: "manual", ids: [] });
    expect([...pageOne, ...pageTwo].some((id) => isSelected(deselectAll(), id))).toBe(false);
  });

  it("does not add the same patient twice", () => {
    const once = togglePatient(deselectAll(), "p1");
    const again = togglePatient(once, "p1");
    expect(again).toEqual({ mode: "manual", ids: [] });
    expect(uniqueIds(["p1", "p1", "p2", "p1"])).toEqual(["p1", "p2"]);
    expect(selectionPayload({ mode: "manual", ids: ["b", "a", "b"] }, EMPTY_FILTERS).patient_ids).toEqual(["b", "a"]);
  });

  it("sends composable filters for the server to apply", () => {
    const payload = selectionPayload(selectAllMatching(), {
      ...EMPTY_FILTERS,
      search: " Asha ",
      segment: "general_ent",
      appointment: "upcoming",
      registeredFrom: "2026-01-01",
    });
    expect(payload.mode).toBe("matching");
    expect(payload.filters).toMatchObject({
      search: "Asha",
      opted_in_only: true,
      active_only: true,
      segment: "general_ent",
      appointment: "upcoming",
      registered_from: "2026-01-01",
    });
  });
});
