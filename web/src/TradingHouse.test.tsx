import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import TradingHouse from "./TradingHouse";
import { actionPresentation, publicEventText, tradeEffectText } from "./battlePresentation";
import type { BattleView, CompletedAction, TradingHouseEffect } from "./battleTypes";
const view = {
  building_supply: [{ kind: "factory", name: "工厂" }],
  players: [{ seat: 0, plantations: [{ kind: "corn", colonists: 1 }], buildings: [{ kind: "factory", colonists: 1 }], quarries: [{ colonists: 1 }] }],
} as BattleView;
const action: CompletedAction = {
  actor: 0, source: "MODEL", submitter: "SYSTEM", sequence: 3, label: "出售咖啡", round: 2,
  phase: "trader", role: "trader", semantic_action: { action_type: "sell_good", good: "coffee" },
  public_events: [{ event_type: "good_sold", actor: 0, player: 0, good: "coffee", doubloons: 7 }], display_effects: [],
};
const effect: TradingHouseEffect = { kind: "TRADING_HOUSE", before: ["corn", "indigo", "sugar"], sold_good: "coffee", after: [], full_contents: ["corn", "indigo", "sugar", "coffee"], filled_then_cleared: true, cleared: true };
afterEach(cleanup);
describe("trading house and committed action details", () => {
  it("always renders four commodity slots and accurate live capacity", () => {
    render(<TradingHouse contents={["corn", "coffee"]} highlightIndex={1} highlightToken="new-sale" />);
    const slots = within(screen.getByRole("list", { name: "交易厅四个货位" })).getAllByRole("listitem");
    expect(slots).toHaveLength(4);
    expect(slots[0]).toHaveClass("commodity-corn");
    expect(slots[1]).toHaveClass("commodity-coffee", "is-new-sale");
    expect(slots[2]).toHaveTextContent("空位");
    expect(screen.getByText("占用 2/4 · 剩余 2")).toBeTruthy();
  });
  it("explains the fourth sale, full clearance and revenue without changing current empty slots", () => {
    const summary = tradeEffectText(effect, action, ["甲"]);
    render(<TradingHouse contents={[]} summary={"最近交易 · 第2轮：" + summary} />);
    expect(screen.getByText(/甲卖入咖啡，收入7钱/)).toBeTruthy();
    expect(screen.getByText(/已满4\/4/)).toBeTruthy();
    expect(screen.getByText(/货物返还供应/)).toBeTruthy();
    expect(screen.getByText("占用 0/4 · 剩余 4")).toBeTruthy();
    expect(screen.getAllByText("空位")).toHaveLength(4);
  });
  it("explains a clear-only transition without inventing a sale", () => {
    const summary = tradeEffectText({ ...effect, sold_good: null, filled_then_cleared: false, before: effect.full_contents }, action, ["甲"]);
    expect(summary).toContain("自动清空");
    expect(summary).not.toContain("卖入");
    expect(summary).not.toContain("null");
  });
  it("names acquired plantations and production quantities, never raw objects", () => {
    expect(publicEventText({ event_type: "plantation_taken", actor: 0, plantation: "coffee", player: 0 }, ["甲"], view)).toContain("领取咖啡农田");
    expect(publicEventText({ event_type: "goods_produced", actor: 0, player: 0, goods: [["corn", 2], ["coffee", 1]] }, ["甲"], view)).toContain("玉米×2、咖啡×1");
    const allocations = publicEventText({ event_type: "colonists_allocated", actor: 0, player: 0, placements: [["building:0", 1], ["plantation:0", 1], ["quarry:0", 1]] }, ["甲"], view);
    expect(allocations).toContain("工厂工位1 1人");
    expect(allocations).toContain("玉米农田1 1人");
    expect(allocations).toContain("采石场1 1人");
    expect(publicEventText({ event_type: "unrecognized", actor: 0, good: { private: "object" } }, ["甲"], view)).not.toContain("[object");
  });
  it("prefers frozen Mayor workstation labels and lists all stored commodity quantities", () => {
    const mayor = actionPresentation({ ...action, allocation_details: [{ target_id: "building:0", label: "旧局大糖厂", amount: 2 }], public_events: [{ event_type: "colonists_allocated", actor: 0, placements: [["building:0", 2]] }] }, ["甲"], view).join(" ");
    expect(mayor).toContain("旧局大糖厂 2人");
    expect(mayor).not.toContain("工厂工位");
    const storage = actionPresentation({ ...action, public_events: [], semantic_action: { action_type: "submit_storage_plan", goods_by_type: [["corn", 2], ["coffee", 3]] } }, ["甲"], view).join(" ");
    expect(storage).toContain("仓储保留：玉米×2、咖啡×3");
  });
});
