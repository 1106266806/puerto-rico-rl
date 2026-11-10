import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MayorAllocationEditor, { MAYOR_DRAFT_PREFIX, mayorDraftIdentity } from "./MayorAllocationEditor";
import type { BattleGame, ColonistAllocation } from "./battleTypes";

const game = { game_id: "ux-game", branch_id: "ux-branch", revision: 2, decision_seq: 7 } as BattleGame;
const allocation: ColonistAllocation = {
  allocation_key: "stable-allocation", decision_key: "cursor-revision-2", actor: 1, total: 5, received: 2,
  initial_unassigned: 3, can_submit: true, targets: [
    { target_id: "building:0", label: "大靛蓝染坊", kind: "building", capacity: 3, current: 1, initial: 1 },
    { target_id: "plantation:0", label: "玉米农田1", kind: "plantation", capacity: 1, current: 1, initial: 1 },
    { target_id: "quarry:0", label: "采石场1", kind: "quarry", capacity: 1, current: 0, initial: 0 },
    { target_id: "san_juan", label: "圣胡安", kind: "san_juan", capacity: 79, current: 1, initial: 1 },
  ],
};
function showStations(stationFor: (targetId: string) => { controls: ReactNode } | undefined) {
  return allocation.targets.map(target => <div key={target.target_id}>{stationFor(target.target_id)?.controls}</div>);
}
function fillPlan() {
  fireEvent.click(screen.getByRole("button", { name: "大靛蓝染坊增加1人" }));
  fireEvent.click(screen.getByRole("button", { name: "大靛蓝染坊增加1人" }));
  fireEvent.click(screen.getByRole("button", { name: "采石场1增加1人" }));
}
describe("complete Mayor allocation draft", () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });
  afterEach(cleanup);
  it("shows every stable workstation, keeps existing work and submits exactly one complete plan", async () => {
    const submit = vi.fn().mockResolvedValue(true);
    render(<MayorAllocationEditor game={game} allocation={allocation} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    expect(screen.getByLabelText("大靛蓝染坊人数")).toHaveValue(1);
    expect(screen.getByLabelText("玉米农田1人数")).toHaveValue(1);
    expect(screen.getByLabelText("采石场1人数")).toHaveValue(0);
    expect(screen.getByText("待分配").textContent).toBeTruthy();
    expect(screen.getByRole("button", { name: "确认完整分配" })).toBeDisabled();
    fillPlan();
    expect(screen.getByLabelText("采石场1人数")).toHaveValue(1);
    fireEvent.click(screen.getByRole("button", { name: "玉米农田1减少1人" }));
    fireEvent.click(screen.getByRole("button", { name: "玉米农田1增加1人" }));
    expect(submit).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "确认完整分配" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenCalledWith([
      { target_id: "building:0", amount: 3 }, { target_id: "plantation:0", amount: 1 },
      { target_id: "quarry:0", amount: 1 }, { target_id: "san_juan", amount: 0 },
    ]);
    await waitFor(() => expect(localStorage.getItem(MAYOR_DRAFT_PREFIX + mayorDraftIdentity(game, allocation))).toBeNull());
  });
  it("restores a draft across pause revisions without overwriting ongoing edits", () => {
    const submit = vi.fn().mockResolvedValue(false);
    const key = mayorDraftIdentity(game, allocation);
    const { rerender, unmount } = render(<MayorAllocationEditor key={key} game={game} allocation={allocation} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    fireEvent.click(screen.getByRole("button", { name: "大靛蓝染坊增加1人" }));
    const paused = { ...allocation, can_submit: false, decision_key: "cursor-revision-3" };
    rerender(<MayorAllocationEditor key={key} game={{ ...game, revision: 3 }} allocation={paused} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    expect(screen.getByLabelText("大靛蓝染坊人数")).toHaveValue(2);
    expect(screen.getByLabelText("大靛蓝染坊人数")).not.toBeDisabled();
    unmount();
    render(<MayorAllocationEditor game={{ ...game, revision: 3 }} allocation={paused} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    expect(screen.getByLabelText("大靛蓝染坊人数")).toHaveValue(2);
    expect(screen.getByText(/已恢复同一决策的本机草稿/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "确认完整分配" })).toBeDisabled();
    expect(submit).not.toHaveBeenCalled();
  });
  it("resets only the local draft and derives unavoidable San Juan overflow", () => {
    const crowded = { ...allocation, total: 9, allocation_key: "crowded", targets: allocation.targets.map(target => ({ ...target })) };
    const submit = vi.fn();
    render(<MayorAllocationEditor game={game} allocation={crowded} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    fillPlan();
    expect(screen.getByText("圣胡安待命").querySelector("b")?.textContent).toBe("4");
    fireEvent.click(screen.getByRole("button", { name: "恢复棋盘布局" }));
    expect(screen.getByLabelText("大靛蓝染坊人数")).toHaveValue(1);
    expect(screen.getByLabelText("采石场1人数")).toHaveValue(0);
    expect(submit).not.toHaveBeenCalled();
  });
  it("keeps a draft when submission remains uncertain and blocks sends after local save failure", async () => {
    const submit = vi.fn().mockResolvedValue(false);
    render(<MayorAllocationEditor game={game} allocation={allocation} locked={false} readOnly={false} onSubmit={submit}>{showStations}</MayorAllocationEditor>);
    fillPlan(); fireEvent.click(screen.getByRole("button", { name: "确认完整分配" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByRole("button", { name: "确认完整分配" })).not.toBeDisabled());
    expect(localStorage.getItem(MAYOR_DRAFT_PREFIX + mayorDraftIdentity(game, allocation))).not.toBeNull();
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("draft storage full"); });
    fireEvent.click(screen.getByRole("button", { name: "确认完整分配" }));
    await screen.findByRole("alert");
    expect(submit).toHaveBeenCalledTimes(1);
  });
  it("rejects stale or corrupted draft values rather than silently applying them", () => {
    const identity = mayorDraftIdentity(game, allocation);
    localStorage.setItem(MAYOR_DRAFT_PREFIX + identity, JSON.stringify({ version: 1, identity, source: "CURRENT_BOARD_DRAFT", values: { "building:0": 77 } }));
    render(<MayorAllocationEditor game={game} allocation={allocation} locked={false} readOnly={false} onSubmit={vi.fn()}>{showStations}</MayorAllocationEditor>);
    expect(screen.getByLabelText("大靛蓝染坊人数")).toHaveValue(1);
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "确认完整分配" })).toBeDisabled();
    expect(localStorage.getItem(MAYOR_DRAFT_PREFIX + identity)).toContain("77");
  });
});
