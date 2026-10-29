import { useCallback, useEffect, useMemo, useState } from "react";

import HumanPlay from "./HumanPlay";
import BattlePlay from "./BattlePlay";

type ActionPayload = Record<string, unknown> & { action_type: string };
type GameResponse = { game_id: string; view: GameView; decision: Decision | null };
type Decision = { actor: number; kind: string; context: Record<string, unknown> };
type GameView = {
  round: number;
  governor: number;
  phase: string;
  current_actor: number | null;
  current_role: string | null;
  visible_plantations: string[];
  colonist_supply: number;
  colonist_ship: number;
  vp_supply: number;
  goods_supply: Record<string, number>;
  role_doubloon_bonuses: Record<string, number>;
  players: Array<{
    seat: number;
    name: string;
    doubloons: number;
    secret_vp: number | null;
    secret_vp_hidden: boolean;
    goods: Record<string, number>;
    plantations: Array<{ kind: string; colonists: number }>;
    quarries: Array<{ colonists: number }>;
    buildings: Array<{ kind: string; colonists: number }>;
    san_juan_colonists: number;
  }>;
};

const roleLabels: Record<string, string> = {
  settler: "Settler",
  mayor: "Mayor",
  builder: "Builder",
  craftsman: "Craftsman",
  trader: "Trader",
  captain: "Captain",
  prospector: "Prospector",
};

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail ?? "Request failed");
  return body as T;
}

function actionLabel(action: ActionPayload): string {
  if (action.action_type === "choose_role") return `Choose ${roleLabels[String(action.role)] ?? action.role}`;
  if (action.action_type === "choose_plantation") {
    if (action.take_quarry) return "Take a quarry";
    return `Take ${String(action.plantation ?? "plantation")} tile`;
  }
  if (action.action_type === "build_building") return `Build ${String(action.building)}`;
  if (action.action_type === "sell_good") return `Sell ${String(action.good)}`;
  if (action.action_type === "ship_goods") return `Ship ${String(action.good)}`;
  if (action.action_type === "use_wharf") return `Use Wharf · ${String(action.good)}`;
  if (action.action_type === "produce_goods") return "Produce goods";
  if (action.action_type === "choose_craftsman_bonus_good") return `Bonus ${String(action.good)}`;
  if (action.action_type === "use_hacienda") return "Use Hacienda";
  if (action.action_type === "use_hospice") return "Use Hospice";
  if (action.action_type === "use_university") return "Use University";
  if (action.action_type === "submit_colonist_allocation") return "Confirm allocation";
  if (action.action_type === "submit_storage_plan") return "Confirm storage";
  return "Pass";
}

function LegacyApp() {
  const [game, setGame] = useState<GameResponse | null>(null);
  const [actions, setActions] = useState<ActionPayload[]>([]);
  const [seed, setSeed] = useState("42");
  const [debug, setDebug] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (gameId: string, debugMode = debug) => {
    const suffix = debugMode ? "&debug=true" : "";
    const response = await request<GameResponse>(`/api/games/${gameId}?viewer=0${suffix}`);
    const legal = await request<{ actions: ActionPayload[] }>(`/api/games/${gameId}/legal-actions?viewer=0`);
    setGame(response);
    setActions(legal.actions);
  }, [debug]);

  const createGame = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await request<GameResponse>("/api/games", {
        method: "POST",
        body: JSON.stringify({ seed: Number(seed), governor: 0, human_seat: 0, bot_seats: [1, 2, 3] }),
      });
      setGame(created);
      await refresh(created.game_id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create game");
    } finally {
      setBusy(false);
    }
  }, [refresh, seed]);

  useEffect(() => { void createGame(); }, []);

  const submit = async (action: ActionPayload) => {
    if (!game) return;
    setBusy(true);
    setError(null);
    try {
      await request<GameResponse>(`/api/games/${game.game_id}/actions`, {
        method: "POST",
        body: JSON.stringify(action),
      });
      await refresh(game.game_id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action rejected");
    } finally {
      setBusy(false);
    }
  };

  const currentPlayer = useMemo(
    () => game?.view.players.find((player) => player.seat === game.view.current_actor),
    [game],
  );

  return (
    <main className="table-shell">
      <header className="masthead">
        <div><p className="eyebrow">BASIC GAME · FOUR PLAYERS</p><h1>Puerto Rico</h1></div>
        <div className="header-actions">
          <a href="/battle">本地四人对战 V2</a>
          <a href="/human">旧版真人对战</a>
          <label className="seed-control">Seed <input value={seed} onChange={(event) => setSeed(event.target.value)} /></label>
          <button className="secondary-button" onClick={() => void createGame()} disabled={busy}>Restart</button>
          <button className="debug-button" onClick={() => { setDebug((value) => !value); if (game) void refresh(game.game_id, !debug); }}>
            {debug ? "DEBUG on" : "Debug"}
          </button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}
      {!game ? <div className="loading">Setting the table…</div> : (
        <>
          <section className="table-board">
            <div className="resource-strip">
              <div><span>Round</span><strong>{String(game.view.round).padStart(2, "0")}</strong></div>
              <div><span>Governor</span><strong>Seat {game.view.governor + 1}</strong></div>
              <div><span>Colonists</span><strong>{game.view.colonist_supply} + {game.view.colonist_ship} ship</strong></div>
              <div><span>VP supply</span><strong>{game.view.vp_supply}</strong></div>
              <div><span>Phase</span><strong>{game.view.phase}</strong></div>
            </div>

            <div className="role-row">
              {Object.entries(game.view.role_doubloon_bonuses).map(([role, bonus]) => (
                <article className="role-card" key={role}>
                  <span className="role-index">ROLE</span>
                  <h2>{roleLabels[role]}</h2><p>{bonus} doubloons</p>
                </article>
              ))}
            </div>

            <div className="center-panel">
              <div>
                <span className="eyebrow">CURRENT DECISION · {game.decision?.kind ?? "terminal"}</span>
                <h2>{currentPlayer ? `${currentPlayer.name} to act` : "Game complete"}</h2>
                <p>{game.view.visible_plantations.length} plantation tiles visible · current role {game.view.current_role ?? "—"}</p>
              </div>
              <div className="market-placeholder">{game.view.visible_plantations.join(" · ") || "No tiles"}</div>
            </div>

            <div className="action-panel">
              <span className="eyebrow">LEGAL ACTIONS</span>
              <div className="action-list">
                {actions.length ? actions.map((action, index) => (
                  <button key={`${action.action_type}-${index}`} onClick={() => void submit(action)} disabled={busy}>
                    {actionLabel(action)}
                  </button>
                )) : <span className="muted">Waiting for the next decision…</span>}
              </div>
            </div>
          </section>

          <section className="players-grid">
            {game.view.players.map((player) => (
              <article className={player.seat === game.view.current_actor ? "player-card active" : "player-card"} key={player.seat}>
                <div className="player-card__top">
                  <div><span className="eyebrow">PLAYER {player.seat + 1}</span><h2>{player.name}</h2></div>
                  <span className="coin">{player.doubloons} ◈</span>
                </div>
                <div className="player-card__body">
                  <span>{player.plantations.length} plantations</span><span>{player.buildings.length} buildings</span>
                  <span>{Object.values(player.goods).reduce((sum, count) => sum + count, 0)} goods</span>
                  <span>{player.secret_vp_hidden ? "VP hidden" : `${player.secret_vp ?? 0} VP`}</span>
                </div>
              </article>
            ))}
          </section>
        </>
      )}
    </main>
  );
}

export default function App() {
  return ["/battle", "/human-v2"].includes(window.location.pathname) ? <BattlePlay /> : window.location.pathname === "/human" ? <HumanPlay /> : <LegacyApp />;
}
