import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import HumanPlay from "./HumanPlay";

const game = {
  game_id: "human-0123456789abcdef0123456789abcdef", decision_seq: 7, bot_pending: false,
  model: { model_id: "F21_r0A", checkpoint_sha256: "580CBF55FA05022F", inference_mode: "deterministic" },
  actions: [{ action_id: 1, label: "选择市长" }], micro: null,
  human_decisions: [{ sequence: 2, label: "选择移民" }], annotations: [],
  view: {
    round: 1, governor: 0, current_actor: 0, current_role: null,
    role_availability: { mayor: true }, role_doubloon_bonuses: { mayor: 2 },
    visible_plantations: ["corn"], quarry_supply: 8, colonist_supply: 75, colonist_ship: 4,
    vp_supply: 100, goods_supply: { corn: 10 }, trading_house: [],
    cargo_ships: [{ ship_id: 0, capacity: 5, load: 2, good: "corn" }],
    building_supply: [{ kind: "factory", name: "工厂", count: 2, cost: 7, vp: 3, capacity: 1 }],
    players: [0, 1, 2, 3].map(seat => ({ seat, name: "Player", doubloons: 3, secret_vp: seat === 0 ? 0 : null, goods: { corn: 0 }, plantations: [], quarries: [], buildings: [], san_juan_colonists: 0, selected_role: null })),
    events: [], game_over: false,
  },
};

function response(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } });
}

describe("Frozen model human play", () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });
  afterEach(cleanup);

  it("does not create a game on mount and displays the actual model", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async url => String(url).endsWith("/models") ? response({ models: [{ model_id: "F21_r0A", label: "F21 r0A", default: true, available: true }, { model_id: "F32_s0U", label: "F32 s0U（已独立确认）", default: false, available: true }] }) : response(game));
    render(<HumanPlay />);
    await waitFor(() => expect(screen.getByRole("button", { name: "新建冻结模型对局" })).not.toBeDisabled());
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "新建冻结模型对局" }));
    await screen.findByText(/对手：F21_r0A/);
    expect(screen.getByText(/1号船：2\/5/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "选择市长" })).toBeTruthy();
    expect(localStorage.getItem("puerto-rico-human-session-v1")).toBe(game.game_id);
  });

  it("restores a saved session and persists one idempotent action request", async () => {
    localStorage.setItem("puerto-rico-human-session-v1", game.game_id);
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () => response(game));
    render(<HumanPlay />);
    const choose = await screen.findByRole("button", { name: "选择市长" });
    fireEvent.click(choose); fireEvent.click(choose);
    await waitFor(() => expect(localStorage.getItem("puerto-rico-human-pending-v1")).toBeNull());
    const posts = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/actions"));
    expect(posts).toHaveLength(1);
    const request = JSON.parse(String(posts[0][1]?.body));
    expect(request.decision_seq).toBe(7);
    expect(request.action_id).toBe(1);
    expect(typeof request.request_id).toBe("string");
    expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("debug") && !String(url).includes("viewer"))).toBe(true);
  });

  it("keeps an uncertain action for retry without a new request id", async () => {
    localStorage.setItem("puerto-rico-human-session-v1", game.game_id);
    let lost = true;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async url => {
      if (String(url).endsWith("/actions") && lost) { lost = false; throw new Error("lost response"); }
      return response(game);
    });
    render(<HumanPlay />);
    fireEvent.click(await screen.findByRole("button", { name: "选择市长" }));
    await screen.findByRole("alert");
    const saved = localStorage.getItem("puerto-rico-human-pending-v1");
    expect(saved).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "重试同一动作" }));
    await waitFor(() => expect(localStorage.getItem("puerto-rico-human-pending-v1")).toBeNull());
    const posts = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/actions"));
    expect(posts).toHaveLength(2);
    expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
  });

  it("renders composite choices and submits an optional annotation", async () => {
    localStorage.setItem("puerto-rico-human-session-v1", game.game_id);
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => response({ ...game, micro: { kind: "mayor", values: [1], index: 1, total: 4, remaining: 3, targets: [{ label: "工厂", capacity: 1 }] } }));
    render(<HumanPlay />);
    await screen.findByText(/共有4人，剩余3人/);
    fireEvent.change(screen.getByLabelText("批注对应动作"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("决策批注"), { target: { value: "准备下轮生产" } });
    fireEvent.click(screen.getByRole("button", { name: "保存批注" }));
    await waitFor(() => expect(screen.getByLabelText("决策批注")).toHaveValue(""));
    expect(screen.queryByRole("button", { name: /下载完整回放/ })).toBeNull();
  });
  it("creates an explicitly selected H and preserves a restored game's identity", async () => {
    const h = { ...game, model: { ...game.model, model_id: "F32_s0U" } };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async url => String(url).endsWith("/models") ? response({ models: [{ model_id: "F21_r0A", label: "F21 r0A", default: true, available: true }, { model_id: "F32_s0U", label: "F32 s0U（已独立确认）", default: false, available: true }] }) : response(h));
    render(<HumanPlay />);
    await waitFor(() => expect(screen.getByRole("button", { name: "新建冻结模型对局" })).not.toBeDisabled());
    fireEvent.change(screen.getByLabelText("对手模型"), { target: { value: "F32_s0U" } });
    fireEvent.click(screen.getByRole("button", { name: "新建冻结模型对局" }));
    await screen.findByText(/对手：F32_s0U/);
    const created = fetchMock.mock.calls.find(([url, options]) => String(url) === "/api/human-games" && options?.method === "POST");
    expect(JSON.parse(String(created?.[1]?.body))).toEqual({ model_id: "F32_s0U" });
    fireEvent.change(screen.getByLabelText("对手模型"), { target: { value: "F21_r0A" } });
    expect(screen.getByText(/对手：F32_s0U/)).toBeTruthy();
  });

});
