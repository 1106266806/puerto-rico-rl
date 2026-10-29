import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CorrectionPanel from "./CorrectionPanel";
import type { BattleGame } from "./battleTypes";

const board = {
  players: [0, 1, 2, 3].map(seat => ({ seat, doubloons: 3, vp_chips: 0, vp_overflow: 0, goods: { corn: 0 }, plantations: [{ kind: "corn", colonists: 0 }], quarries: [], buildings: [], san_juan_colonists: 0 })),
  face_up_plantations: ["corn"], quarry_supply: 8, colonist_supply: 75, colonist_ship: 4, vp_supply: 100,
  goods_supply: { corn: 10 }, building_supply: { factory: 2 }, trading_house: [],
  cargo_ships: [{ ship_id: 0, capacity: 5, good: null, load: 0 }],
};
const game = {
  game_id: "battle-one", branch_id: "main", revision: 3, decision_seq: 4, paused: true,
  seat_names: ["甲", "乙", "丙", "丁"], view: { building_supply: [{ kind: "factory", name: "工厂", capacity: 1 }] },
} as BattleGame;
const response = (value: unknown) => new Response(JSON.stringify(value), { status: 200 });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("referee correction form", () => {
  it("previews controlled edits before forking, keeps paused, and resets preview on draft changes", async () => {
    const onFork = vi.fn().mockResolvedValue(undefined);
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options) => {
      if (String(url).endsWith("/history")) return response({ checkpoints: [{ sequence: 0, label: "开局", decision_kind: "choose_role", editable: true }] });
      if (String(url).includes("/correction-board")) return response({ checkpoint_seq: 0, requested_checkpoint_seq: 0, board, editable: true, rewound_micro_group: false });
      const request = JSON.parse(String(options?.body));
      return response({ checkpoint_seq: 0, next_actor: 0, changes: [{ path: "players.0.doubloons", before: 3, after: request.patch.players[0].doubloons }] });
    });
    render(<CorrectionPanel game={game} locked={false} onFork={onFork} />);
    await screen.findByLabelText("座位1金钱");
    expect(screen.getByLabelText("座位1金钱")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "确认创建新分支，保持暂停" })).toBeNull();
    fireEvent.click(screen.getByLabelText("编辑公开棋盘"));
    fireEvent.change(screen.getByLabelText("座位1金钱"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("修正理由"), { target: { value: "按实物纠正漏记金钱" } });
    fireEvent.click(screen.getByRole("button", { name: "预览并核验修正" }));
    await screen.findByText("修正预览 · 尚未改动原局");
    expect(onFork).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "确认创建新分支，保持暂停" }));
    expect(onFork).toHaveBeenCalledWith(expect.objectContaining({ checkpoint_seq: 0, reason: "按实物纠正漏记金钱", submitter: "REFEREE", patch: expect.objectContaining({ players: expect.any(Array) }) }));
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/resume"))).toBe(false);
    fireEvent.change(screen.getByLabelText("修正理由"), { target: { value: "更新原因" } });
    expect(screen.queryByRole("button", { name: "确认创建新分支，保持暂停" })).toBeNull();
  });

  it("allows only pure rewind at a noneditable checkpoint and reports micro rewind", async () => {
    const onFork = vi.fn().mockResolvedValue(undefined);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options) => {
      if (String(url).endsWith("/history")) return response({ checkpoints: [{ sequence: 3, label: "分配殖民者", decision_kind: "mayor", editable: false }] });
      if (String(url).includes("/correction-board")) return response({ checkpoint_seq: 2, requested_checkpoint_seq: 3, board, editable: false, rewound_micro_group: true });
      expect(JSON.parse(String(options?.body)).patch).toEqual({});
      return response({ checkpoint_seq: 2, requested_checkpoint_seq: 3, next_actor: 1, changes: [] });
    });
    render(<CorrectionPanel game={game} locked={false} onFork={onFork} />);
    await screen.findByText(/已退回该组合开始前的完整状态/);
    expect(screen.getByLabelText("编辑公开棋盘")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("修正理由"), { target: { value: "回退误录动作" } });
    fireEvent.click(screen.getByRole("button", { name: "预览并核验修正" }));
    await screen.findByText("纯回退，所选历史点的棋盘保持原样。");
    fireEvent.click(screen.getByRole("button", { name: "确认创建新分支，保持暂停" }));
    await waitFor(() => expect(onFork).toHaveBeenCalledWith(expect.objectContaining({ checkpoint_seq: 3, patch: {} })));
  });

  it("reloads history and board independently when moving to a child branch or new revision", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async url => {
      const child = String(url).includes("/child-game/");
      if (String(url).endsWith("/history")) return response({ checkpoints: [{ sequence: 0, label: child ? "子分支起点" : "原局起点", decision_kind: "choose_role", editable: true }] });
      const currentBoard = structuredClone(board);
      currentBoard.players[0].doubloons = child ? 9 : 3;
      return response({ checkpoint_seq: 0, requested_checkpoint_seq: 0, board: currentBoard, editable: true, rewound_micro_group: false });
    });
    const { rerender } = render(<CorrectionPanel game={game} locked={false} onFork={vi.fn()} />);
    await waitFor(() => expect(screen.getByLabelText("座位1金钱")).toHaveValue(3));
    rerender(<CorrectionPanel game={{ ...game, game_id: "child-game", revision: 0 }} locked={false} onFork={vi.fn()} />);
    await waitFor(() => expect(screen.getByLabelText("座位1金钱")).toHaveValue(9));
    expect(screen.getByRole("option", { name: /子分支起点/ })).toBeTruthy();
    expect(screen.queryByText("正在核验历史局面…")).toBeNull();
    rerender(<CorrectionPanel game={{ ...game, game_id: "child-game", revision: 1 }} locked={false} onFork={vi.fn()} />);
    await waitFor(() => expect(screen.getByLabelText("座位1金钱")).toHaveValue(9));
    expect(screen.getByLabelText("修正历史点")).not.toBeDisabled();
  });
});
