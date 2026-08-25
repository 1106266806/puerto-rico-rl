import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";

const view = {
  round: 1,
  governor: 0,
  phase: "role_selection",
  current_actor: 0,
  current_role: null,
  visible_plantations: ["corn", "indigo"],
  colonist_supply: 75,
  colonist_ship: 4,
  vp_supply: 100,
  goods_supply: { corn: 10, indigo: 11, sugar: 11, tobacco: 9, coffee: 9 },
  role_doubloon_bonuses: {
    settler: 0,
    mayor: 0,
    builder: 0,
    craftsman: 0,
    trader: 0,
    captain: 0,
    prospector: 0,
  },
  players: [0, 1, 2, 3].map((seat) => ({
    seat,
    name: `Player ${seat + 1}`,
    doubloons: 3,
    secret_vp: seat === 0 ? 0 : null,
    secret_vp_hidden: seat !== 0,
    goods: { corn: 0, indigo: 0, sugar: 0, tobacco: 0, coffee: 0 },
    plantations: [],
    quarries: [],
    buildings: [],
    san_juan_colonists: 0,
  })),
};

const game = { game_id: "game-test", view, decision: { actor: 0, kind: "choose_role", context: {} } };

function response(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the table and legal actions from the API", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/games" || url.includes("/actions")) return response(game);
      if (url.includes("/legal-actions")) {
        return response({ actions: [{ action_type: "pass_optional_action" }] });
      }
      return response(game);
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("Puerto Rico")).toBeTruthy());
    await waitFor(() => expect(screen.getByRole("button", { name: "Pass" })).toBeTruthy());
    expect(screen.getByText("Player 1")).toBeTruthy();
    expect(fetchMock.mock.calls.every(([input]) => String(input).startsWith("/api/"))).toBe(true);
  });
});
