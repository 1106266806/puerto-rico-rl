import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import BattlePlay from "./BattlePlay";
import { BATTLE_EXITED, BATTLE_LAST, BATTLE_PENDING, persistPending, type PendingRequest } from "./battleClient";
import type { BattleGame } from "./battleTypes";

const game: BattleGame = {
  game_id: "battle-one", branch_id: "main", revision: 7, decision_seq: 5, mode: "H1_A3",
  seat_sources: ["MODEL", "MODEL", "HUMAN", "MODEL"], seat_names: ["甲", "乙", "丙", "丁"],
  display_mode: "OPEN_VP", paused: false, actor: 2, bot_pending: false,
  model: { model_id: "F21_r0A", checkpoint_sha256: "580CBF55FA05022F", inference_mode: "deterministic" },
  actions: [{ action_id: 1, label: "选择市长" }], micro: null, human_decisions: [], annotations: [],
  view: {
    round: 1, governor: 0, current_actor: 2, current_role: null,
    role_availability: { mayor: true }, role_doubloon_bonuses: { mayor: 2 },
    visible_plantations: ["corn"], quarry_supply: 8, colonist_supply: 75, colonist_ship: 4,
    vp_supply: 84, goods_supply: { corn: 10 }, trading_house: [],
    cargo_ships: [{ ship_id: 0, capacity: 5, load: 2, good: "corn" }],
    building_supply: [{ kind: "factory", name: "工厂", count: 2, cost: 7, vp: 3, capacity: 1 }],
    players: [0, 1, 2, 3].map(seat => ({ seat, name: "Player", doubloons: 3, secret_vp: seat + 3, goods: { corn: 0 }, plantations: [], quarries: [], buildings: [], san_juan_colonists: 0, selected_role: null })),
    events: [], game_over: false,
  },
};
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } }); }
function snapshot(value: BattleGame, body?: BodyInit | null) {
  const request = body ? JSON.parse(String(body)) : null;
  return response({ ...value, ...(request ? { receipt: { request_id: request.request_id, committed: true } } : {}) });
}
function mockFetch(handler?: (url: string, options?: RequestInit) => Promise<Response> | Response) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
    const url = String(input);
    if (url === "/api/v2/models") return response({ models: [{ model_id: "F21_r0A", label: "F21 r0A", available: true }] });
    return handler ? handler(url, options) : snapshot(game, options?.body);
  });
}
function savedAction(): PendingRequest {
  return { version: 2, game_id: game.game_id, path: "/api/v2/human-games/" + game.game_id + "/actions", kind: "提交行动", created_at: "2026-10-29T00:00:00Z", body: { request_id: "fixed-request", branch_id: "main", revision: 7, decision_seq: 5, actor: 2, action_id: 1, submitter: "HUMAN" } };
}

describe("local battle v2", () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });
  afterEach(cleanup);

  it("creates arbitrary seats and freezes the registered model without starting on mount", async () => {
    const fetchMock = mockFetch();
    render(<BattlePlay />);
    await waitFor(() => expect(screen.getByRole("button", { name: "创建新对局" })).not.toBeDisabled());
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
    fireEvent.change(screen.getByLabelText("座位1类型"), { target: { value: "MODEL" } });
    fireEvent.change(screen.getByLabelText("座位3类型"), { target: { value: "HUMAN" } });
    fireEvent.click(screen.getByRole("button", { name: "创建新对局" }));
    await screen.findByText("会话 battle-one");
    const [, options] = fetchMock.mock.calls.find(([url, init]) => String(url) === "/api/v2/human-games" && init?.method === "POST")!;
    expect(JSON.parse(String(options?.body))).toMatchObject({ mode: "H1_A3", human_seats: [2], model_id: "F21_r0A" });
    expect(localStorage.getItem(BATTLE_PENDING)).toBeNull();
    expect(screen.getByText("行动：丙 · 座位3")).toBeTruthy();
    expect(screen.getAllByText("筹码 VP")).toHaveLength(4);
  });

  it("chooses a role on its public card and places roles already picked this round last", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fixture: BattleGame = {
      ...game,
      actions: [
        { action_id: 1, label: "选择市长", target: { area: "roles", key: "mayor" } },
        { action_id: 2, label: "选择建筑师", target: { area: "roles", key: "builder" } },
      ],
      view: {
        ...game.view,
        role_availability: { settler: false, mayor: true, builder: true },
        role_doubloon_bonuses: { settler: 0, mayor: 2, builder: 1 },
      },
    };
    const fetchMock = mockFetch((_, options) => snapshot(fixture, options?.body));
    render(<BattlePlay />);

    const roles = await screen.findByRole("region", { name: "角色牌" });
    const mayor = within(roles).getByRole("button", { name: "选择市长" });
    expect(mayor).toHaveTextContent("金币 2");
    expect(within(screen.getByRole("region", { name: "当前行动" })).queryByRole("button", { name: "选择市长" })).toBeNull();
    const cards = [...roles.querySelectorAll(".battle-board-choice")];
    expect(cards.map(card => card.querySelector("strong")?.textContent)).toEqual(["市长", "建筑师", "移民"]);
    expect(cards[2]).toHaveClass("is-unavailable");
    expect(cards[2]).toHaveTextContent("本轮已选");
    expect(within(roles).queryByRole("button", { name: "选择移民" })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "前往角色牌操作" }));
    expect(roles).toHaveFocus();

    fireEvent.click(mayor);
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url, options]) => String(url).endsWith("/actions") && options?.method === "POST")).toHaveLength(1));
    const post = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/actions"))!;
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ branch_id: "main", revision: 7, decision_seq: 5, actor: 2, action_id: 1, submitter: "HUMAN" });
  });

  it("buys from the expanded building market with purchasable cards first and sold-out cards last", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fixture: BattleGame = {
      ...game,
      actions: [
        { action_id: 32, label: "建造小靛蓝工厂", target: { area: "buildings", key: "small_indigo_plant" } },
        { action_id: 112, label: "跳过可选行动", target: { area: "buildings", key: "pass" } },
      ],
      view: {
        ...game.view,
        current_role: "builder",
        building_supply: [
          { kind: "wharf", name: "码头", count: 0, cost: 9, vp: 3, capacity: 1 },
          ...game.view.building_supply,
          { kind: "small_indigo_plant", name: "小靛蓝工厂", count: 3, cost: 1, vp: 1, capacity: 1 },
        ],
      },
    };
    const fetchMock = mockFetch((_, options) => snapshot(fixture, options?.body));
    render(<BattlePlay />);

    const market = await screen.findByRole("region", { name: "建筑市场" });
    const build = within(market).getByRole("button", { name: "建造小靛蓝工厂" });
    expect(build).toHaveTextContent("余 3 · 标价 1");
    expect(within(market).getByRole("button", { name: "跳过可选行动" })).toBeEnabled();
    const cards = [...market.querySelectorAll(".battle-board-choice")];
    expect(cards.map(card => card.querySelector("b")?.textContent)).toEqual(["小靛蓝工厂", "工厂", "码头"]);
    expect(cards[2]).toHaveClass("is-unavailable");
    expect(cards[2]).toHaveTextContent("售罄");
    expect(within(market).queryByRole("button", { name: "建造码头" })).toBeNull();

    fireEvent.click(build);
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url, options]) => String(url).endsWith("/actions") && options?.method === "POST")).toHaveLength(1));
    const post = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/actions"))!;
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ actor: 2, action_id: 32, decision_seq: 5 });
  });

  it("verifies the saved cursor, stays out after reload and resumes without sending an action", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fetchMock = mockFetch();
    const first = render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "保存并退出" }));

    await screen.findByText("已核验服务端存档 · 第 1 轮 · 行动编号 5");
    expect(screen.queryByRole("region", { name: "当前行动" })).toBeNull();
    expect(localStorage.getItem(BATTLE_EXITED)).toBe(game.game_id);
    const gameReads = () => fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/battle-one"));
    expect(gameReads()).toHaveLength(2);

    first.unmount();
    render(<BattlePlay />);
    const resume = await screen.findByRole("button", { name: "继续已保存对局" });
    expect(gameReads()).toHaveLength(2);
    fireEvent.click(resume);
    await screen.findByRole("button", { name: "选择市长" });
    expect(gameReads()).toHaveLength(3);
    expect(localStorage.getItem(BATTLE_EXITED)).toBeNull();
    expect(screen.getByRole("heading", { name: "播放已暂停" })).toBeVisible();
    expect(fetchMock.mock.calls.every(([, init]) => init?.method === "GET")).toBe(true);
  });

  it("shows occupied and empty work sites from the latest server snapshot", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const player = {
      ...game.view.players[2],
      plantations: [{ kind: "corn", colonists: 1 }],
      quarries: [{ colonists: 0 }],
      buildings: [{ kind: "factory", colonists: 0 }],
    };
    const withSites = (workers: number, revision: number): BattleGame => ({
      ...game,
      revision,
      view: {
        ...game.view,
        players: game.view.players.map(seat => seat.seat === player.seat
          ? { ...player, buildings: [{ kind: "factory", colonists: workers }] } : seat),
      },
    });
    let state = withSites(0, 7);
    mockFetch(() => snapshot(state));
    render(<BattlePlay />);
    const panel = await screen.findByRole("region", { name: "玩家棋盘" });
    const occupied = within(panel).getByLabelText("已上工 1 人，容量 1 人");
    expect(occupied.closest(".battle-worksite-tile")).toHaveTextContent("玉米");
    expect(occupied.closest(".battle-worksite-tile")).toHaveAttribute("data-staffed", "true");
    expect(within(panel).getAllByLabelText("已上工 0 人，容量 1 人").map(node => node.closest(".battle-worksite-tile")?.getAttribute("data-staffed"))).toEqual(["false", "false"]);
    state = withSites(1, 8);
    fireEvent.click(screen.getByRole("button", { name: "刷新当前局" }));
    await within(panel).findByText("2 处已上工");
    expect(within(panel).getAllByLabelText("已上工 1 人，容量 1 人")).toHaveLength(2);
  });

  it("keeps the table open while a pending request or stale snapshot prevents exit", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    persistPending(savedAction());
    const fetchMock = mockFetch();
    const first = render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "保存并退出" }));
    await screen.findByText("请先核验或重试待确认请求，再退出。");
    expect(localStorage.getItem(BATTLE_PENDING)).toContain("fixed-request");
    expect(localStorage.getItem(BATTLE_EXITED)).toBeNull();
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/battle-one"))).toHaveLength(1);

    first.unmount();
    localStorage.removeItem(BATTLE_PENDING);
    let reads = 0;
    fetchMock.mockImplementation(async (input) => String(input) === "/api/v2/models"
      ? response({ models: [] })
      : snapshot({ ...game, decision_seq: reads++ ? 4 : 5 }));
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "保存并退出" }));
    await screen.findByText("服务返回的对局进度与当前记录不符，请刷新核验。");
    expect(screen.getByRole("region", { name: "当前行动" })).toBeVisible();
    expect(localStorage.getItem(BATTLE_EXITED)).toBeNull();
  });

  it("persists and reads back a request before transmission; retries the identical request after a lost response", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    let lose = true;
    const fetchMock = mockFetch((url, options) => {
      if (url.endsWith("/actions")) {
        expect(JSON.parse(localStorage.getItem(BATTLE_PENDING)!)).toMatchObject({ body: JSON.parse(String(options?.body)) });
        if (lose) { lose = false; throw new Error("response lost"); }
      }
      return snapshot(game, options?.body);
    });
    render(<BattlePlay />);
    const action = await screen.findByRole("button", { name: "选择市长" });
    fireEvent.click(action); fireEvent.click(action);
    await screen.findByRole("alert");
    const saved = localStorage.getItem(BATTLE_PENDING);
    expect(saved).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "重试同一请求" }));
    await waitFor(() => expect(localStorage.getItem(BATTLE_PENDING)).toBeNull());
    const posts = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/actions"));
    expect(posts).toHaveLength(2);
    expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
    expect(JSON.parse(String(posts[0][1]?.body))).toMatchObject({ actor: 2, submitter: "HUMAN" });
  });

  it("does not send when local request persistence fails", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fetchMock = mockFetch();
    render(<BattlePlay />);
    const action = await screen.findByRole("button", { name: "选择市长" });
    const original = Storage.prototype.setItem;
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (this: Storage, key, value) {
      if (key === BATTLE_PENDING) throw new Error("local storage full");
      return original.call(this, key, value);
    });
    fireEvent.click(action);
    await screen.findByRole("alert");
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
  });

  it("restores pending after refresh and retains it on NOT_FOUND", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id); persistPending(savedAction());
    const fetchMock = mockFetch(url => url.includes("/requests/") ? response({ status: "NOT_FOUND" }) : snapshot(game));
    render(<BattlePlay />);
    await screen.findByRole("button", { name: "选择市长" });
    expect(screen.getByRole("button", { name: "选择市长" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "核验保存状态" }));
    await screen.findByText(/NOT_FOUND/);
    expect(localStorage.getItem(BATTLE_PENDING)).not.toBeNull();
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
  });

  it("clears pending only after a matching durable commit or rejection receipt", async () => {
    persistPending(savedAction());
    mockFetch(url => url.includes("/requests/") ? response({ status: "COMMITTED", snapshot: game, receipt: { request_id: "fixed-request", committed: true } }) : snapshot(game));
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "核验保存状态" }));
    await waitFor(() => expect(localStorage.getItem(BATTLE_PENDING)).toBeNull());
    expect(screen.getByRole("button", { name: "选择市长" })).not.toBeDisabled();
  });

  it("does not clear corrupted local pending evidence when opening a new game", async () => {
    localStorage.setItem(BATTLE_PENDING, "broken");
    const fetchMock = mockFetch();
    render(<BattlePlay />);
    await waitFor(() => expect(screen.getByRole("button", { name: "创建新对局" })).not.toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: "创建新对局" }));
    await screen.findByRole("alert");
    expect(localStorage.getItem(BATTLE_PENDING)).toBe("broken");
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
  });

  it("ignores a late response from a previously selected session", async () => {
    localStorage.setItem(BATTLE_LAST, "old-game");
    let finishOld!: (value: Response) => void;
    mockFetch(url => url.endsWith("old-game") ? new Promise<Response>(resolve => { finishOld = resolve; }) : snapshot({ ...game, game_id: "new-game" }));
    render(<BattlePlay />);
    fireEvent.click(screen.getByRole("button", { name: "新建 / 继续" }));
    fireEvent.change(screen.getByLabelText("继续会话编号"), { target: { value: "new-game" } });
    fireEvent.click(screen.getByRole("button", { name: "恢复 / 刷新" }));
    await screen.findByText("会话 new-game");
    finishOld(snapshot({ ...game, game_id: "old-game" }));
    await waitFor(() => expect(localStorage.getItem(BATTLE_LAST)).toBe("new-game"));
    expect(screen.queryByText("会话 old-game")).toBeNull();
  });

  it("shows bounded allocation details and referee source for a three-human table", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fixture = { ...game, mode: "H3_A1" as const, seat_sources: ["HUMAN", "MODEL", "HUMAN", "HUMAN"], micro: { kind: "mayor", index: 0, values: [1], total: 4, remaining: 3, targets: [{ label: "工厂", capacity: 1 }] } };
    const fetchMock = mockFetch((_url, options) => snapshot(fixture, options?.body));
    render(<BattlePlay />);
    await screen.findByText("总计4人 · 剩余3人");
    expect(screen.getByLabelText("录入来源")).toHaveValue("REFEREE");
    fireEvent.click(screen.getByRole("button", { name: "选择市长" }));
    await waitFor(() => expect(localStorage.getItem(BATTLE_PENDING)).toBeNull());
    const post = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/actions"))!;
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ actor: 2, submitter: "REFEREE" });
  });

  it("keeps an uncertain compute request and marks pause as awaiting server confirmation", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    persistPending({ ...savedAction(), kind: "AI计算中", path: "/api/v2/human-games/" + game.game_id + "/advance", body: { ...savedAction().body, submitter: "SYSTEM" } });
    const fixture = { ...game, actor: 0, bot_pending: true, actions: [], view: { ...game.view, current_actor: 0 } };
    mockFetch(url => url.endsWith("/advance") ? Promise.reject(new Error("compute response uncertain")) : snapshot(fixture));
    render(<BattlePlay />);
    await screen.findByText("行动：甲 · 座位1");
    fireEvent.click(screen.getByRole("button", { name: "暂停 / 裁判修正" }));
    await screen.findByText(/服务尚未确认暂停/);
    expect(localStorage.getItem(BATTLE_PENDING)).not.toBeNull();
    expect(screen.queryByText("已暂停")).toBeNull();
  });

  it("accepts a durable rejection while retaining a request on an unproven error", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    mockFetch((url, options) => {
      if (url.endsWith("/actions")) {
        const request = JSON.parse(String(options?.body));
        return response({ detail: "请求已持久拒绝", request_id: request.request_id, request_status: "REJECTED", terminal: true }, 409);
      }
      return snapshot(game);
    });
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "选择市长" }));
    await screen.findByText("请求已持久拒绝");
    expect(localStorage.getItem(BATTLE_PENDING)).toBeNull();
  });

  it("does not let initial restore overwrite a concurrently created new game", async () => {
    localStorage.setItem(BATTLE_LAST, "old-game");
    let finishOld!: (value: Response) => void;
    mockFetch((url, options) => {
      if (url.endsWith("old-game")) return new Promise<Response>(resolve => { finishOld = resolve; });
      return snapshot({ ...game, game_id: "new-created" }, options?.body);
    });
    render(<BattlePlay />);
    fireEvent.click(screen.getByRole("button", { name: "新建 / 继续" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "创建新对局" })).not.toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: "创建新对局" }));
    await screen.findByText("会话 new-created");
    finishOld(snapshot({ ...game, game_id: "old-game" }));
    await waitFor(() => expect(localStorage.getItem(BATTLE_LAST)).toBe("new-created"));
    expect(screen.queryByText("会话 old-game")).toBeNull();
  });

  it.each(["saved", "failed"] as const)("shows terminal report status %s without replaying a move", async (status) => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const terminal: BattleGame = {
      ...game, actor: null, actions: [], match_report: status,
      view: { ...game.view, game_over: true, ranking_groups: [[0, 1], [2], [3]], final_scores: { "0": 33, "1": 33, "2": 22, "3": 21 } },
    };
    const fetchMock = mockFetch(() => response(terminal));
    render(<BattlePlay />);
    await screen.findByText("最终得分");
    expect(screen.getByText(/第1名（并列）/)).toBeTruthy();
    if (status === "saved") {
      expect(screen.getByText("runs/local_battle_ux/战报/")).toBeTruthy();
      expect(screen.getByText("中文战报和 JSON 对局记录已保存")).toBeTruthy();
    } else {
      expect(screen.getByText(/自动战报未能完整生成/)).toBeTruthy();
      expect(screen.queryByText("中文战报和 JSON 对局记录已保存")).toBeNull();
    }
    expect(screen.getByRole("button", { name: "导出对局记录" })).toBeEnabled();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });

  it("allows the referee to pause after a terminal move and select an earlier checkpoint", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const terminal = { ...game, mode: "H3_A1" as const, actor: null, actions: [], view: { ...game.view, game_over: true } };
    const fetchMock = mockFetch((url, options) => url.endsWith("/history") ? response({ checkpoints: [] }) : snapshot({ ...terminal, paused: url.endsWith("/pause") }, options?.body));
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "暂停 / 裁判修正" }));
    await screen.findByText("裁判修正 · 创建新分支");
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/pause"))).toBe(true);
    expect(screen.getByLabelText("修正历史点")).toBeTruthy();
  });

  it("views the source game read-only and retains a route back to the corrected branch", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const child = { ...game, paused: true, parent: { game_id: "source-game" } };
    const source = { ...game, game_id: "source-game", actor: 0, bot_pending: true, actions: [] };
    const fetchMock = mockFetch(url => snapshot(url.endsWith("source-game") ? source : child));
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "查看来源对局" }));
    await screen.findByText("会话 source-game");
    expect(screen.getByText("来源对局只读查看")).toBeTruthy();
    expect(screen.getByRole("button", { name: "暂停 / 裁判修正" })).toBeDisabled();
    await new Promise(resolve => setTimeout(resolve, 230));
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "返回修正分支" }));
    await screen.findByText("会话 battle-one");
  });

  it("resets event loading when switching games while an old event page is pending", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    let finishEvents!: (value: Response) => void;
    mockFetch(url => url.includes("/events?") ? new Promise<Response>(resolve => { finishEvents = resolve; }) : snapshot({ ...game, game_id: url.endsWith("another-game") ? "another-game" : game.game_id }));
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "从头读取完整事件" }));
    await screen.findByRole("button", { name: "读取历史中…" });
    fireEvent.click(screen.getByRole("button", { name: "新建 / 继续" }));
    fireEvent.change(screen.getByLabelText("继续会话编号"), { target: { value: "another-game" } });
    fireEvent.click(screen.getByRole("button", { name: "恢复 / 刷新" }));
    await screen.findByText("会话 another-game");
    expect(screen.getByRole("button", { name: "从头读取完整事件" })).not.toBeDisabled();
    finishEvents(response({ events: [], next_seq: -1, has_more: false }));
    await waitFor(() => expect(screen.getByRole("button", { name: "从头读取完整事件" })).not.toBeDisabled());
  });

  it("does not leave local AI dispatch halted after a durable pause rejection and explicit refresh", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const ai = { ...game, actor: 0, bot_pending: true, actions: [] };
    const fetchMock = mockFetch((url, options) => {
      if (url.endsWith("/pause")) {
        const request = JSON.parse(String(options?.body));
        return response({ detail: "暂停旧游标已拒绝", request_id: request.request_id, request_status: "REJECTED", terminal: true }, 409);
      }
      return snapshot(url.endsWith("/advance") ? game : ai, options?.body);
    });
    render(<BattlePlay />);
    fireEvent.click(await screen.findByRole("button", { name: "暂停 / 裁判修正" }));
    await screen.findByText("暂停旧游标已拒绝");
    fireEvent.click(screen.getByRole("button", { name: "刷新当前局" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "自动播放" })).not.toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: "自动播放" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/advance"))).toBe(true));
  });

  it("edits Mayor worksites on the acting player's island and city before one complete submission", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const allocation = { allocation_key: "stable", decision_key: "cursor", actor: 2, total: 2, received: 1, initial_unassigned: 1, can_submit: true, targets: [
      { target_id: "plantation:0", kind: "plantation", label: "玉米农田1", capacity: 1, initial: 1, current: 1 },
      { target_id: "quarry:0", kind: "quarry", label: "采石场1", capacity: 1, initial: 0, current: 0 },
      { target_id: "building:0", kind: "building", label: "工厂", capacity: 1, initial: 0, current: 0 },
      { target_id: "san_juan", kind: "san_juan", label: "圣胡安", capacity: 79, initial: 0, current: 0 },
    ] };
    const worksites = {
      plantations: [{ kind: "corn", colonists: 1 }],
      quarries: [{ colonists: 0 }],
      buildings: [{ kind: "factory", colonists: 0 }],
    };
    const view = {
      ...game.view,
      current_role: "mayor",
      players: game.view.players.map(player => [1, 2].includes(player.seat) ? { ...player, ...worksites } : player),
    };
    const fixture = { ...game, allocation, micro: null, actions: [], view };
    const updated = {
      ...fixture,
      decision_seq: 6,
      allocation: null,
      view: {
        ...view,
        players: view.players.map(player => player.seat === 2
          ? { ...player, buildings: [{ kind: "factory", colonists: 1 }] }
          : player),
      },
    };
    const fetchMock = mockFetch((url, options) => snapshot(url.endsWith("/colonist-allocation") ? updated : fixture, options?.body));
    render(<BattlePlay />);

    const actingPlayer = (await screen.findByRole("heading", { name: "丙", level: 3 })).closest("article")!;
    const otherPlayer = screen.getByRole("heading", { name: "乙", level: 3 }).closest("article")!;
    const editor = within(actingPlayer).getByRole("region", { name: "市长整单分配" });
    expect(screen.getAllByRole("region", { name: "市长整单分配" })).toHaveLength(1);
    expect(within(screen.getByRole("region", { name: "当前行动" })).queryByRole("button", { name: "确认完整分配" })).toBeNull();
    expect(otherPlayer.querySelector("input[type='number']")).toBeNull();

    const quarryButton = within(editor).getByRole("button", { name: "采石场1增加1人" });
    const factoryButton = within(editor).getByRole("button", { name: "工厂增加1人" });
    expect(within(editor).getByLabelText("玉米农田1人数").closest(".battle-worksite-tile"))
      .toHaveAttribute("data-target-id", "plantation:0");
    const quarryTile = quarryButton.closest(".battle-worksite-tile");
    const factoryTile = factoryButton.closest(".battle-worksite-tile");
    expect(quarryTile).toHaveAttribute("data-target-id", "quarry:0");
    expect(factoryTile).toHaveAttribute("data-target-id", "building:0");
    expect(quarryTile).toHaveAttribute("data-staffed", "false");
    expect(factoryTile?.closest(".battle-city")).not.toBeNull();
    expect(quarryTile?.closest(".battle-city")).toBeNull();
    fireEvent.click(quarryButton);
    expect(quarryTile).toHaveAttribute("data-staffed", "true");
    expect(factoryButton).toBeDisabled();
    fireEvent.click(within(editor).getByRole("button", { name: "采石场1减少1人" }));
    fireEvent.click(factoryButton);
    expect(quarryTile).toHaveAttribute("data-staffed", "false");
    expect(factoryTile).toHaveAttribute("data-staffed", "true");
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);

    fireEvent.click(within(editor).getByRole("button", { name: "确认完整分配" }));
    await waitFor(() => expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1));
    const post = fetchMock.mock.calls.find(([, options]) => options?.method === "POST")!;
    expect(String(post[0])).toContain("/colonist-allocation");
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ branch_id: "main", revision: 7, decision_seq: 5, actor: 2, submitter: "HUMAN", placements: [
      { target_id: "plantation:0", amount: 1 }, { target_id: "quarry:0", amount: 0 }, { target_id: "building:0", amount: 1 }, { target_id: "san_juan", amount: 0 },
    ] });
    await waitFor(() => expect(screen.queryByRole("region", { name: "市长整单分配" })).toBeNull());
  });

  it("checks Captain cargo in any order on the acting player's board and submits one plan", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const storage = {
      actor: 2,
      goods: ["corn", "indigo", "sugar", "tobacco", "coffee"],
      current: [2, 0, 3, 0, 1],
      values: [0, 0, 0, 0, 0],
      index: 0,
      plans: [
        [0, 0, 0, 0, 0], [1, 0, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 0, 1],
        [2, 0, 0, 0, 0], [2, 0, 1, 0, 0], [2, 0, 0, 0, 1],
        [0, 0, 3, 0, 0], [1, 0, 3, 0, 0], [0, 0, 3, 0, 1],
      ],
      can_submit: true,
    };
    const cargo = { corn: 2, indigo: 0, sugar: 3, tobacco: 0, coffee: 1 };
    const fixture: BattleGame = {
      ...game,
      storage,
      micro: { kind: "storage", index: 0, values: storage.values, goods: ["玉米", "靛蓝", "糖", "烟草", "咖啡"], current: storage.current },
      actions: [{ action_id: 4096, label: "保留玉米 0 桶" }, { action_id: 4097, label: "保留玉米 1 桶" }],
      view: { ...game.view, current_role: "captain", players: game.view.players.map(player => ({ ...player, goods: cargo })) },
    };
    const updated: BattleGame = { ...game, decision_seq: 11 };
    const fetchMock = mockFetch((url, options) => snapshot(url.endsWith("/storage-plan") ? updated : fixture, options?.body));
    const page = render(<BattlePlay />);

    const actor = (await screen.findByRole("heading", { name: "丙", level: 3 })).closest("article")!;
    const bystander = screen.getByRole("heading", { name: "乙", level: 3 }).closest("article")!;
    const editor = within(actor).getByRole("region", { name: "船长保留货物" });
    expect(screen.getAllByRole("region", { name: "船长保留货物" })).toHaveLength(1);
    expect(within(bystander).queryByRole("checkbox")).toBeNull();
    expect(within(screen.getByRole("region", { name: "当前行动" })).queryByRole("button", { name: "保留玉米 1 桶" })).toBeNull();
    expect(editor.querySelectorAll(".battle-storage-good")).toHaveLength(5);

    const coffee = within(editor).getByRole("checkbox", { name: "保留1桶咖啡" });
    const allSugar = within(editor).getByRole("checkbox", { name: "整种保留糖（3桶）" });
    const allCorn = within(editor).getByRole("checkbox", { name: "整种保留玉米（2桶）" });
    fireEvent.click(coffee);
    expect(coffee).toBeChecked();
    fireEvent.click(allSugar);
    expect(allSugar).toBeChecked();
    expect(allCorn).toBeDisabled();
    fireEvent.click(allSugar);
    expect(allSugar).not.toBeChecked();
    expect(allCorn).not.toBeDisabled();
    fireEvent.click(allSugar);
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);

    page.unmount();
    render(<BattlePlay />);
    const restored = await screen.findByRole("region", { name: "船长保留货物" });
    expect(within(restored).getByRole("checkbox", { name: "保留1桶咖啡" })).toBeChecked();
    expect(within(restored).getByRole("checkbox", { name: "整种保留糖（3桶）" })).toBeChecked();
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);

    fireEvent.click(within(restored).getByRole("button", { name: "确认保留方案" }));
    await waitFor(() => expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1));
    const [url, options] = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(String(url)).toBe(`/api/v2/human-games/${game.game_id}/storage-plan`);
    expect(JSON.parse(String(options?.body))).toMatchObject({ branch_id: "main", revision: 7, decision_seq: 5, actor: 2, submitter: "HUMAN", kept: [0, 0, 3, 0, 1] });
    await waitFor(() => expect(screen.queryByRole("region", { name: "船长保留货物" })).toBeNull());
  });

  it("keeps already recorded Captain quantities fixed when resuming an older storage step", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const fixture: BattleGame = {
      ...game,
      actions: [],
      view: { ...game.view, current_role: "captain" },
      storage: {
        actor: 2, goods: ["corn", "indigo", "sugar", "tobacco", "coffee"],
        current: [2, 0, 3, 0, 1], values: [2, 0, 0, 0, 0], index: 2,
        plans: [[2, 0, 0, 0, 0], [2, 0, 1, 0, 0], [2, 0, 0, 0, 1]], can_submit: true,
      },
    };
    const updated: BattleGame = { ...game, decision_seq: 9 };
    const fetchMock = mockFetch((url, options) => snapshot(url.endsWith("/storage-plan") ? updated : fixture, options?.body));
    render(<BattlePlay />);

    const editor = await screen.findByRole("region", { name: "船长保留货物" });
    expect(within(editor).getByText("已记录 2 桶")).toBeVisible();
    expect(within(editor).queryByRole("checkbox", { name: /玉米/ })).toBeNull();
    fireEvent.click(within(editor).getByRole("checkbox", { name: "保留1桶糖" }));
    fireEvent.click(within(editor).getByRole("button", { name: "确认保留方案" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "船长保留货物" })).toBeNull());
    const post = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/storage-plan"))!;
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ decision_seq: 5, kept: [2, 0, 1, 0, 0] });
  });

  it("retains the last trading summary and sells in the single live trading house", async () => {
    localStorage.setItem(BATTLE_LAST, game.game_id);
    const trading = { actor: 0, source: "MODEL", submitter: "SYSTEM", sequence: 1, label: "出售玉米", round: 1, role: "trader", phase: "trader", semantic_action: { action_type: "sell_good", good: "corn" }, public_events: [{ event_type: "good_sold", actor: 0, good: "corn", doubloons: 2 }], display_effects: [{ kind: "TRADING_HOUSE" as const, before: [], sold_good: "corn", after: ["corn"], full_contents: ["corn"], filled_then_cleared: false, cleared: false }] };
    const unrelated = { ...trading, sequence: 5, label: "选择商人", semantic_action: { action_type: "choose_role", role: "trader" }, public_events: [], display_effects: [] };
    const fixture: BattleGame = {
      ...game,
      actions: [{ action_id: 94, label: "出售咖啡", target: { area: "trade", key: "coffee" } }],
      last_trading_action: trading,
      last_completed_action: unrelated,
      view: { ...game.view, round: 2, current_role: "trader", trading_house: ["corn"] },
    };
    const fetchMock = mockFetch((_, options) => snapshot(fixture, options?.body));
    render(<BattlePlay />);
    const trade = await screen.findByRole("region", { name: /^交易厅$/ });
    expect(screen.getAllByText("占用 1/4 · 剩余 3")).toHaveLength(1);
    expect(screen.getAllByText(/最近交易 · 第1轮：.*卖入玉米，收入2钱/)).toHaveLength(1);
    expect(document.querySelectorAll(".is-new-sale")).toHaveLength(1);
    fireEvent.click(within(trade).getByRole("button", { name: "出售咖啡" }));
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url, options]) => String(url).endsWith("/actions") && options?.method === "POST")).toHaveLength(1));
    const post = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/actions"))!;
    expect(JSON.parse(String(post[1]?.body))).toMatchObject({ actor: 2, action_id: 94, decision_seq: 5 });
  });
});
