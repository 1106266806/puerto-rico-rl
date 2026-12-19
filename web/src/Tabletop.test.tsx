import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { BattleGame } from "./battleTypes";
import { Desk } from "./Tabletop";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});
function renderTable(locked = false, setup?: (game: BattleGame) => void) {
  const choose = vi.fn();
  const noop = () => {};
  const game: BattleGame = {
    game_id: "example",
    branch_id: "example",
    decision_seq: 3,
    revision: 3,
    mode: "H1_A3",
    seat_sources: ["HUMAN", "MODEL", "MODEL", "MODEL"],
    seat_names: ["玩家 4", "玩家 1", "玩家 2", "玩家 3"],
    model: { model_id: "test", checkpoint_sha256: "test", inference_mode: "test" },
    display_mode: "OPEN_VP",
    paused: false,
    actor: 0,
    bot_pending: false,
    actions: [{ label: "选择市长", action_id: 49, target: { area: "roles", key: "mayor" } }],
    human_decisions: [],
    annotations: [],
    micro: null,
    view: {
      round: 2,
      governor: 2,
      initial_governor: 1,
      current_actor: 0,
      current_role: null,
      public_chips: { "1": 3, "2": 1, "3": 0 },
      role_availability: { mayor: true },
      role_doubloon_bonuses: {},
      visible_plantations: ["corn", "indigo", "coffee", "sugar", "tobacco"],
      quarry_supply: 5,
      colonist_supply: 60,
      colonist_ship: 17,
      vp_supply: 90,
      goods_supply: {},
      trading_house: ["sugar", "corn"],
      cargo_ships: [5, 6, 7].map((capacity, ship_id) => ({
        capacity,
        ship_id,
        good: ship_id === 0 ? "corn" : null,
        load: ship_id === 0 ? 2 : 0,
      })),
      building_supply: [],
      players: [0, 1, 2, 3].map((seat) => ({
        seat,
        name: "",
        doubloons: 3,
        secret_vp: seat === 0 ? 7 : 99,
        goods: {},
        plantations: Array.from({ length: 7 }, () => ({ kind: "sugar", colonists: 1 })),
        quarries: [{ colonists: 0 }],
        buildings: [],
        san_juan_colonists: 0,
        selected_role: null,
      })),
      events: [],
      game_over: false,
    },
  };
  setup?.(game);
  const submit = vi
    .fn<(placements: { target_id: string; amount: number }[]) => Promise<boolean>>()
    .mockResolvedValue(true);
  const result = render(
    <Desk
      game={game}
      actions={game.actions}
      choose={choose}
      editor=""
      allocation={game.allocation ?? null}
      onAllocation={submit}
      edit={noop}
      editing={false}
      disabled={locked}
      status=""
      speed={1}
      changeSpeed={noop}
      playback={false}
      togglePlayback={noop}
      step={noop}
      classic={noop}
      exit={noop}
      submitter="HUMAN"
      setSubmitter={noop}
      presentation={[]}
    />,
  );
  return { choose, game, submit, ...result };
}
it("shows the real human seat, public totals and all staffed plots even beyond six", () => {
  const { container } = renderTable();
  expect(container.querySelector("article .badge")).toHaveTextContent("玩家 4");
  expect(container.querySelector("aside .badge")).toHaveTextContent("玩家 1");
  expect(container.querySelector("aside .vp + b")).toHaveTextContent("3");
  expect(container.querySelector("article .vp + b")).toHaveTextContent("7");
  expect(container.querySelectorAll(".mini [data-field]")).toHaveLength(21);
  expect(container.querySelectorAll(".mini [data-quarry]")).toHaveLength(3);
  expect(container.querySelectorAll("article .discbar .disc")).toHaveLength(7);
  expect(container.querySelectorAll("article .discbar .hole")).toHaveLength(1);
  expect(container.querySelectorAll(".waiting .disc")).toHaveLength(17);
  expect(container.querySelectorAll(".trade .slot")).toHaveLength(4);
  expect(container.querySelectorAll(".trade .hex")).toHaveLength(2);
  expect(Array.from(container.querySelectorAll(".hold"), (e) => e.querySelectorAll(".slot").length)).toEqual([
    5, 6, 7,
  ]);
});
it("uses the service action ID even when it differs from card position", () => {
  const { choose, game } = renderTable();
  fireEvent.click(screen.getByRole("button", { name: "选择市长" }));
  expect(choose).toHaveBeenCalledExactlyOnceWith(game.actions[0]);
});
it("blocks repeated input while a receipt is pending", () => {
  const { choose } = renderTable(true);
  fireEvent.click(screen.getByRole("button", { name: "选择市长" }));
  expect(choose).not.toHaveBeenCalled();
});
function mayorTurn(game: BattleGame, total = 4) {
  const p = game.view.players[0];
  p.plantations = [
    { kind: "corn", colonists: 1 },
    { kind: "corn", colonists: 0 },
  ];
  p.buildings = [
    { kind: "city_hall", colonists: 0 },
    { kind: "large_sugar_mill", colonists: 1 },
  ];
  game.view.building_supply = [
    { kind: "city_hall", name: "市政厅", capacity: 1, cost: 10, count: 0, vp: 4, city_spaces: 2 },
    { kind: "large_sugar_mill", name: "大糖厂", capacity: 3, cost: 4, count: 1, vp: 2, city_spaces: 1 },
  ];
  game.actions = [];
  game.view.current_role = "mayor";
  const target = (id: string, label: string, capacity: number, initial = 0) => ({
    target_id: id,
    label,
    capacity,
    initial,
    current: initial,
    kind: id.split(":")[0],
  });
  game.allocation = {
    allocation_key: "allocation-1",
    decision_key: "cursor-1",
    actor: 0,
    total,
    received: total - 2,
    initial_unassigned: total - 2,
    can_submit: true,
    targets: [
      target("building:0", "市政厅", 1),
      target("building:1", "大糖厂", 3, 1),
      target("plantation:0", "玉米1", 1, 1),
      target("plantation:1", "玉米2", 1),
      target("quarry:0", "采石场", 1),
      target("san_juan", "圣胡安", 79),
    ],
  };
}

it("edits the exact work circle, including after a double-space building, and commits once", async () => {
  const { container, submit } = renderTable(false, mayorTurn);
  expect(container.querySelector("dialog")).toBeNull();
  expect(container.querySelectorAll("article .work-circles button")).toHaveLength(7);
  expect(container.querySelectorAll("article [data-target-id='building:0']")).toHaveLength(1);
  expect(container.querySelectorAll("aside .work-circles")).toHaveLength(0);
  const confirm = screen.getByRole("button", { name: "确认分配" });
  expect(confirm).toBeDisabled();
  const third = screen.getByRole("button", { name: /大糖厂 第3工位/ });
  const second = screen.getByRole("button", { name: /大糖厂 第2工位/ });
  fireEvent.click(third);
  expect(third).toHaveAttribute("aria-pressed", "true");
  expect(second).toHaveAttribute("aria-pressed", "false");
  fireEvent.click(screen.getByRole("button", { name: /采石场 第1工位/ }));
  expect(second).toBeDisabled();
  expect(confirm).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: /玉米1 第1工位/ }));
  expect(confirm).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: /玉米2 第1工位/ }));
  expect(submit).not.toHaveBeenCalled();
  fireEvent.click(confirm);
  fireEvent.click(confirm);
  expect(submit).toHaveBeenCalledExactlyOnceWith([
    { target_id: "building:0", amount: 0 },
    { target_id: "building:1", amount: 2 },
    { target_id: "plantation:0", amount: 0 },
    { target_id: "plantation:1", amount: 1 },
    { target_id: "quarry:0", amount: 1 },
    { target_id: "san_juan", amount: 0 },
  ]);
  await waitFor(() => expect(localStorage.length).toBe(0));
});
it("recovers individual circles across reload and resets only the local draft", () => {
  const first = renderTable(false, mayorTurn);
  fireEvent.click(screen.getByRole("button", { name: /大糖厂 第3工位/ }));
  first.unmount();
  const { submit } = renderTable(false, mayorTurn);
  expect(screen.getByText("已恢复本机草稿")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /大糖厂 第3工位/ })).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "重置" }));
  expect(screen.getByRole("button", { name: /大糖厂 第3工位/ })).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByRole("button", { name: /大糖厂 第1工位/ })).toHaveAttribute("aria-pressed", "true");
  expect(submit).not.toHaveBeenCalled();
});
it("assigns only unavoidable excess to San Juan and prevents submitting with a vacancy", async () => {
  const { container, submit } = renderTable(false, (game) => mayorTurn(game, 10));
  expect(screen.getByText(/圣胡安待命 3/)).toBeInTheDocument();
  const confirm = screen.getByRole("button", { name: "确认分配" });
  expect(confirm).toBeDisabled();
  for (const slot of container.querySelectorAll('article [aria-pressed="false"]')) fireEvent.click(slot);
  fireEvent.click(confirm);
  await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
  expect(submit.mock.calls[0][0]).toContainEqual({ target_id: "san_juan", amount: 3 });
});
it("renders no placement controls during automated moves", () => {
  const { container } = renderTable(false, (game) => {
    mayorTurn(game);
    game.bot_pending = true;
  });
  expect(container.querySelector(".work-circles")).toBeNull();
  expect(screen.queryByRole("button", { name: "确认分配" })).toBeNull();
});
it("locks the entire draft while waiting for the server", () => {
  const { container, submit } = renderTable(true, (game) => mayorTurn(game, 2));
  for (const button of container.querySelectorAll(".work-circles button, .allocation-bar button"))
    expect(button).toBeDisabled();
  expect(submit).not.toHaveBeenCalled();
});
it("blocks confirmation on a failed save and retains a visible explanation", () => {
  renderTable(false, (game) => mayorTurn(game, 3));
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("设备空间不足");
  });
  fireEvent.click(screen.getByRole("button", { name: /采石场 第1工位/ }));
  expect(screen.getByRole("button", { name: "确认分配" })).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("设备空间不足");
});
