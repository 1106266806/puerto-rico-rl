import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import BattlePlay from "./BattlePlay";
import { BATTLE_LAST, BATTLE_PENDING } from "./battleClient";
import { PLAYBACK_SPEED_KEY } from "./battlePresentation";
import type { BattleGame, CompletedAction } from "./battleTypes";

const base: BattleGame = {
  game_id: "ux-game", branch_id: "ux-branch", revision: 0, decision_seq: 0, journal_revision: 0,
  mode: "H1_A3", seat_sources: ["HUMAN", "MODEL", "MODEL", "MODEL"], seat_names: ["甲", "乙", "丙", "丁"],
  model: { model_id: "F21_r0A", checkpoint_sha256: "fixed-checkpoint", inference_mode: "deterministic" },
  display_mode: "OPEN_VP", paused: false, actor: 1, bot_pending: true, actions: [], allocation: null,
  micro: null, human_decisions: [], annotations: [], last_actions: [null, null, null, null], last_completed_action: null, last_trading_action: null,
  view: {
    round: 1, governor: 0, current_actor: 1, current_role: "mayor",
    role_availability: { mayor: false }, role_doubloon_bonuses: { mayor: 0 },
    visible_plantations: ["corn"], quarry_supply: 8, colonist_supply: 75, colonist_ship: 4, vp_supply: 100,
    goods_supply: { corn: 10 }, trading_house: [], cargo_ships: [{ ship_id: 0, capacity: 5, load: 0, good: null }],
    building_supply: [{ kind: "factory", name: "工厂", count: 2, cost: 7, vp: 3, capacity: 1 }],
    players: [0, 1, 2, 3].map(seat => ({ seat, name: "玩家", doubloons: 3, secret_vp: 0, goods: { corn: 0 }, plantations: [], quarries: [], buildings: [], san_juan_colonists: 0, selected_role: null })),
    events: [], game_over: false,
  },
};
function done(sequence: number, lines = 1): CompletedAction {
  return { actor: 1, source: "MODEL", submitter: "SYSTEM", sequence, label: "完整行动" + sequence, round: 1, role: "mayor", phase: "mayor",
    semantic_action: { action_type: "submit_colonist_allocation", placements: [] },
    public_events: Array.from({ length: lines }, (_, index) => ({ event_type: "victory_points_earned", actor: 1, amount: index + 1 })),
    display_effects: [] };
}
function result(sequence: number, action: CompletedAction | null = null): BattleGame {
  return { ...base, decision_seq: sequence, journal_revision: sequence,
    last_actions: [null, action, null, null], last_completed_action: action };
}
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } });
function committed(value: BattleGame, body: BodyInit | null | undefined, micro: boolean | null = null) {
  const request = JSON.parse(String(body));
  return response({ ...value, receipt: { request_id: request.request_id, committed: true,
    ...(micro === null ? {} : { micro_step: micro, semantic_action: micro ? null : value.last_completed_action?.semantic_action ?? { action_type: "pass_optional_action" }, semantic_complete: !micro }) } });
}
async function tick(ms = 0) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
async function settle(turns = 5) { for (let index = 0; index < turns; index++) await tick(0); }
function install(handler: (url: string, options?: RequestInit) => Response | Promise<Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
    if (String(input) === "/api/v2/models") return response({ models: [{ model_id: "F21_r0A", available: true, label: "F21 r0A" }] });
    return handler(String(input), options);
  });
}
describe("AI complete-action playback", () => {
  beforeEach(() => {
    localStorage.clear(); vi.restoreAllMocks(); vi.useFakeTimers(); vi.setSystemTime(new Date("2026-10-29T10:00:00Z"));
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  });
  afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

  it("restores paused and makes a manual step exactly one complete micro group", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let count = 0;
    install((url, options) => {
      if (url.endsWith("/advance")) { ++count; const micro = count < 3; return committed(result(count, micro ? null : done(count)), options?.body, micro); }
      return response(base);
    });
    render(<BattlePlay />); await settle(); await tick(10000);
    expect(count).toBe(0);
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" }));
    await settle(8);
    expect(count).toBe(3);
    expect(screen.getByRole("button", { name: "自动播放" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("上一步：完整行动3")).toBeTruthy();
    await tick(10000); await settle();
    expect(count).toBe(3);
  });

  it("starts a new game automatically only after the first two-second interval and never precomputes", async () => {
    let count = 0;
    install((url, options) => {
      if (url === "/api/v2/human-games") return committed(base, options?.body);
      if (url.endsWith("/advance")) { ++count; return committed(result(count, done(count)), options?.body, false); }
      return response(base);
    });
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "创建新对局" })); await settle();
    expect(screen.getByLabelText("AI动作间隔")).toHaveValue("2");
    expect(count).toBe(0);
    await tick(1999); await settle(); expect(count).toBe(0);
    await tick(1); await settle(); expect(count).toBe(1);
    await tick(1999); await settle(); expect(count).toBe(1);
    await tick(1); await settle(); expect(count).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "暂停播放" }));
    await tick(10000); await settle(); expect(count).toBe(2);
  });

  it("stops group continuation after pause and does not cancel an in-flight committed micro", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let finish!: (value: Response) => void;
    let firstBody: BodyInit | null | undefined;
    let count = 0;
    install((url, options) => {
      if (!url.endsWith("/advance")) return response(base);
      ++count;
      if (count === 1) { firstBody = options?.body; return new Promise<Response>(resolve => { finish = resolve; }); }
      return committed(result(count, done(count)), options?.body, false);
    });
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" })); await settle();
    expect(count).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "暂停播放" }));
    await act(async () => { finish(committed(result(1), firstBody, true)); }); await settle();
    expect(count).toBe(1);
    expect(localStorage.getItem(BATTLE_PENDING)).toBeNull();
    expect(screen.getByText(/当前AI动作的微步骤已保存/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" })); await settle();
    expect(count).toBe(2);
    await tick(10000); expect(count).toBe(2);
  });

  it("remains paused after hidden and visible transitions despite a late result", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let finish!: (value: Response) => void;
    let body: BodyInit | null | undefined;
    let count = 0;
    install((url, options) => {
      if (!url.endsWith("/advance")) return response(base);
      ++count; body = options?.body; return new Promise<Response>(resolve => { finish = resolve; });
    });
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "自动播放" })); await settle();
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    fireEvent(document, new Event("visibilitychange"));
    await act(async () => { finish(committed(result(1, done(1)), body, false)); }); await settle();
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
    fireEvent(document, new Event("visibilitychange")); await tick(10000); await settle();
    expect(count).toBe(1);
    expect(screen.getByRole("button", { name: "自动播放" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("上一步：完整行动1")).toBeTruthy();
  });

  it("finishes the shown result when switching to single-step during a multiline presentation", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let count = 0;
    install((url, options) => url.endsWith("/advance") ? committed(result(++count, done(count, count === 1 ? 3 : 1)), options?.body, false) : response(base));
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "自动播放" })); await settle();
    expect(count).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" })); await settle();
    expect(count).toBe(2);
    await tick(10000); await settle(); expect(count).toBe(2);
    expect(screen.getByRole("button", { name: "自动播放" })).toHaveAttribute("aria-pressed", "false");
  });

  it("recovers a lost final confirmation via its receipt, resets the group and keeps playback paused", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let count = 0;
    let lostId = "";
    install((url, options) => {
      if (url.includes("/requests/")) return response({ status: "COMMITTED", snapshot: result(2, done(2)), receipt: { request_id: lostId, committed: true, micro_step: false, semantic_action: done(2).semantic_action, semantic_complete: true } });
      if (!url.endsWith("/advance")) return response(base);
      ++count;
      if (count === 2) { lostId = JSON.parse(String(options?.body)).request_id; throw new Error("lost final confirmation"); }
      return committed(result(count, count > 1 ? done(count) : null), options?.body, count === 1);
    });
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" })); await settle(8);
    expect(count).toBe(2); expect(localStorage.getItem(BATTLE_PENDING)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "核验保存状态" })); await settle();
    expect(localStorage.getItem(BATTLE_PENDING)).toBeNull();
    expect(screen.queryByText(/当前AI动作的微步骤已保存/)).toBeNull();
    expect(screen.getByRole("button", { name: "自动播放" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(screen.getByRole("button", { name: "自动播放" }));
    await tick(1999); await settle(); expect(count).toBe(2);
    await tick(1); await settle(); expect(count).toBe(3);
  });

  it("uses the explicit twenty-six micro-step bound and retains saved progress", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let count = 0;
    install((url, options) => url.endsWith("/advance") ? committed(result(++count), options?.body, true) : response(base));
    render(<BattlePlay />); await settle();
    fireEvent.click(screen.getByRole("button", { name: "下一个完整动作" })); await settle(32);
    expect(count).toBe(26);
    expect(screen.getByRole("alert")).toHaveTextContent("26");
    expect(localStorage.getItem(BATTLE_PENDING)).toBeNull();
    await tick(10000); await settle(); expect(count).toBe(26);
  });

  it("persists only supported speed options and pauses on a same-game refresh", async () => {
    localStorage.setItem(BATTLE_LAST, base.game_id);
    let count = 0;
    install((url, options) => url.endsWith("/advance") ? committed(result(++count, done(count)), options?.body, false) : response(result(count, count ? done(count) : null)));
    const { unmount } = render(<BattlePlay />); await settle();
    expect(screen.getByLabelText("AI动作间隔")).toHaveValue("2");
    fireEvent.change(screen.getByLabelText("AI动作间隔"), { target: { value: "5" } });
    expect(localStorage.getItem(PLAYBACK_SPEED_KEY)).toBe("5");
    fireEvent.click(screen.getByRole("button", { name: "自动播放" })); await settle(); expect(count).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "刷新当前局" })); await settle(); await tick(10000);
    expect(count).toBe(1);
    unmount(); render(<BattlePlay />); await settle();
    expect(screen.getByLabelText("AI动作间隔")).toHaveValue("5");
    expect(screen.getByRole("button", { name: "自动播放" })).toHaveAttribute("aria-pressed", "false");
  });
});
