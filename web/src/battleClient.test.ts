import { beforeEach, describe, expect, it, vi } from "vitest";
import { BATTLE_LAST, BATTLE_NAVIGATION, BATTLE_PENDING, persistPending, resetBrowserSaves, snapshotIsOlder, type PendingRequest } from "./battleClient";
const pending: PendingRequest = { version: 2, game_id: "one", path: "/api/v2/human-games/one/actions", kind: "提交", created_at: "now", body: { request_id: "one" } };
describe("battle persistence and snapshot ordering", () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });
  it("rejects a late decision at the same revision and late annotation journals", () => {
    const current = { game_id: "one", revision: 3, decision_seq: 8, journal_revision: 12, annotations: [{ text: "已保存批注" }] };
    expect(snapshotIsOlder(current, { ...current, decision_seq: 7, journal_revision: 13 })).toBe(true);
    expect(snapshotIsOlder(current, { ...current, journal_revision: 11 })).toBe(true);
    expect(snapshotIsOlder(current, { ...current, journal_revision: 12, annotations: [] })).toBe(true);
    expect(snapshotIsOlder(current, { ...current, decision_seq: 9, journal_revision: 13 })).toBe(false);
    expect(snapshotIsOlder(current, { ...current, game_id: "fork", revision: 0, decision_seq: 0 })).toBe(false);
  });
  it("requires local request data to read back exactly before transmission", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(key => key === BATTLE_PENDING ? "corrupted readback" : null);
    expect(() => persistPending(pending)).toThrow("读回失败");
  });
  it("clears only old battle saves and drafts once for an explicit local reset", () => {
    const keys = [BATTLE_LAST, BATTLE_NAVIGATION, BATTLE_PENDING,
      "puerto-rico-battle-ux-mayor-draft-v3:mayor", "puerto-rico-battle-ux-captain-draft-v1:captain"];
    keys.forEach(key => localStorage.setItem(key, "old"));
    localStorage.setItem("unrelated-preference", "keep");
    resetBrowserSaves(undefined);
    expect(localStorage.getItem(BATTLE_LAST)).toBe("old");
    resetBrowserSaves("explicit-local-reset");
    expect(keys.map(key => localStorage.getItem(key))).toEqual(keys.map(() => null));
    expect(localStorage.getItem("unrelated-preference")).toBe("keep");
    localStorage.setItem(BATTLE_LAST, "new");
    resetBrowserSaves("explicit-local-reset");
    expect(localStorage.getItem(BATTLE_LAST)).toBe("new");
  });
});
