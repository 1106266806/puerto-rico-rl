import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { BattleGame } from "./battleTypes";
import { Desk } from "./Tabletop";

afterEach(cleanup);
function renderTable(locked = false) {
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
  const result = render(
    <Desk
      game={game}
      actions={game.actions}
      choose={choose}
      editor=""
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
  return { choose, game, ...result };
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
