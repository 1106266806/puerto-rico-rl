import { useCallback, useEffect, useRef, useState } from "react";

type NamedAction = { action_id: number; label: string };
type Player = {
  seat: number; name: string; doubloons: number; secret_vp: number | null;
  goods: Record<string, number>; plantations: { kind: string; colonists: number }[];
  quarries: { colonists: number }[]; buildings: { kind: string; colonists: number }[];
  san_juan_colonists: number; selected_role: string | null;
};
type Game = {
  game_id: string; decision_seq: number; bot_pending: boolean;
  model: { model_id: string; checkpoint_sha256: string; inference_mode: string };
  actions: NamedAction[];
  human_decisions: { sequence: number; label: string }[];
  annotations: { sequence: number; text: string }[];
  micro: null | {
    kind: string; index: number; values: number[]; remaining?: number; total?: number;
    targets?: { label: string; capacity: number }[]; goods?: string[]; current?: number[];
  };
  view: {
    round: number; governor: number; current_actor: number | null; current_role: string | null;
    role_availability: Record<string, boolean>; role_doubloon_bonuses: Record<string, number>;
    visible_plantations: string[]; quarry_supply: number; colonist_supply: number;
    colonist_ship: number; vp_supply: number; goods_supply: Record<string, number>;
    trading_house: string[]; cargo_ships: { ship_id: number; capacity: number; load: number; good: string | null }[];
    building_supply: { kind: string; name: string; count: number; cost: number; vp: number; capacity: number }[];
    players: Player[]; events: { event_type: string; actor: number | null; [key: string]: unknown }[];
    game_over: boolean; final_scores?: Record<string, number>; ranking_groups?: number[][];
  };
};
type ModelChoice = { model_id: string; label: string; default: boolean; available: boolean };

type Move = { request_id: string; decision_seq: number; action_id: number };
const LAST_SESSION = "puerto-rico-human-session-v1";
const PENDING = "puerto-rico-human-pending-v1";
const roles: Record<string, string> = { settler: "移民", mayor: "市长", builder: "建筑师", craftsman: "工匠", trader: "商人", captain: "船长", prospector: "淘金者" };
const goods: Record<string, string> = { corn: "玉米", indigo: "靛蓝", sugar: "糖", tobacco: "烟草", coffee: "咖啡" };
const eventNames: Record<string, string> = { role_chosen: "选择角色", role_bonus_collected: "领取角色奖励", plantation_taken: "领取种植园", building_built: "购买建筑", colonists_allocated: "分配殖民者", goods_produced: "生产商品", good_sold: "出售商品", goods_shipped: "装运商品", victory_points_earned: "获得分数", cargo_ship_cleared: "货船卸货", game_end_triggered: "触发终局", game_ended: "终局结算", action_passed: "跳过可选行动", round_ended: "本轮结束" };

async function api<T>(url: string, body?: unknown): Promise<T> {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 30000);
  try {
    const response = await fetch(url, {
      method: body === undefined ? "GET" : "POST", signal: abort.signal,
      headers: { "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const raw = await response.text();
    let value;
    try { value = JSON.parse(raw); }
    catch { throw new Error("服务没有返回有效对局数据，请确认后端和前端代理已启动。"); }
    if (!response.ok) throw new Error(value.detail ?? "请求失败，请保留会话编号并重试");
    return value as T;
  } finally { clearTimeout(timer); }
}

function eventText(event: Game["view"]["events"][number], buildingNames: Record<string, string>): string {
  const details = Object.entries(event).filter(([key]) => !["event_type", "sequence", "round_index", "actor"].includes(key)).map(([key, value]) => {
    if (typeof value === "string") return goods[value] ?? roles[value] ?? buildingNames[value] ?? value;
    if (["amount", "quantity", "cost_paid", "bonus_collected", "victory_points"].includes(key)) return `${value}`;
    return "";
  }).filter(Boolean).join(" · ");
  return `${event.actor === null ? "公共" : `座位${event.actor + 1}`} ${eventNames[event.event_type] ?? event.event_type}${details ? `：${details}` : ""}`;
}

export default function HumanPlay() {
  const [modelId, setModelId] = useState("F21_r0A");
  const [modelChoices, setModelChoices] = useState<ModelChoice[]>([]);
  const [game, setGame] = useState<Game | null>(null);
  const [sessionId, setSessionId] = useState(() => localStorage.getItem(LAST_SESSION) ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [commentSeq, setCommentSeq] = useState("");
  const [pending, setPending] = useState<{ game_id: string; request: Move } | null>(() => {
    try { return JSON.parse(localStorage.getItem(PENDING) ?? "null"); } catch { return null; }
  });
  const mounted = useRef(true);
  const acting = useRef(false);
  const currentSession = useRef(sessionId);

  const accept = useCallback((value: Game) => {
    if (!mounted.current) return;
    setGame(value); setSessionId(value.game_id); currentSession.current = value.game_id;
    localStorage.setItem(LAST_SESSION, value.game_id);
  }, []);

  const refresh = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const value = await api<Game>(`/api/human-games/${encodeURIComponent(id)}`);
      if (currentSession.current === id) accept(value);
    } catch (caught) { if (mounted.current) setError(caught instanceof Error ? caught.message : "恢复失败"); }
  }, [accept]);

  useEffect(() => {
    mounted.current = true;
    void api<{ models: ModelChoice[] }>("/api/human-games/models").then(value => {
      if (mounted.current && Array.isArray(value.models)) setModelChoices(value.models);
    }).catch(caught => { if (mounted.current) setError(caught instanceof Error ? caught.message : "模型列表加载失败"); });
    const saved = localStorage.getItem(LAST_SESSION);
    if (saved) void refresh(saved);
    return () => { mounted.current = false; };
  }, [refresh]);

  useEffect(() => {
    if (!game?.bot_pending || busy || error) return;
    const timer = setTimeout(() => void refresh(game.game_id), 300);
    return () => clearTimeout(timer);
  }, [game, busy, error, refresh]);

  const run = async (operation: () => Promise<void>) => {
    if (acting.current) return;
    acting.current = true; setBusy(true); setError(null);
    try { await operation(); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "请求失败"); }
    finally { acting.current = false; setBusy(false); }
  };

  const submit = async (saved: { game_id: string; request: Move }) => {
    await run(async () => {
      localStorage.setItem(PENDING, JSON.stringify(saved)); setPending(saved);
      const value = await api<Game>(`/api/human-games/${saved.game_id}/actions`, saved.request);
      accept(value); localStorage.removeItem(PENDING); setPending(null);
    });
  };

  const newGame = () => run(async () => {
    const value = await api<Game>("/api/human-games", { model_id: modelId });
    accept(value); localStorage.removeItem(PENDING); setPending(null); setCommentSeq("");
  });

  const exportReplay = () => run(async () => {
    if (!game) return;
    const replay = await api<unknown>(`/api/human-games/${game.game_id}/replay`);
    const url = URL.createObjectURL(new Blob([JSON.stringify(replay, null, 2)], { type: "application/json" }));
    const link = document.createElement("a"); link.href = url; link.download = `${game.game_id}.json`; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  const view = game?.view;
  const buildingNames = Object.fromEntries((view?.building_supply ?? []).map(item => [item.kind, item.name]));
  return <main className="table-shell human-play">
    <header className="masthead"><div><p className="eyebrow">标准四人局 · 真人对战</p><h1>波多黎各</h1></div>
      <div className="header-actions"><a href="/">原随机Bot桌</a><label>对手模型 <select aria-label="对手模型" value={modelId} disabled={busy} onChange={event => setModelId(event.target.value)}>
        {modelChoices.length ? modelChoices.map(model => <option key={model.model_id} value={model.model_id} disabled={!model.available}>{model.label}{!model.available ? "（不可用）" : ""}</option>) : <option value="F21_r0A">F21 r0A</option>}
      </select></label><button disabled={busy || !modelChoices.some(model => model.model_id === modelId && model.available)} onClick={() => void newGame()}>新建冻结模型对局</button></div>
    </header>
    <section className="session-controls"><label>会话编号 <input aria-label="会话编号" value={sessionId} onChange={event => setSessionId(event.target.value)} /></label>
      <button disabled={busy || !sessionId} onClick={() => { currentSession.current = sessionId; setError(null); void refresh(sessionId); }}>继续 / 刷新对局</button>
      <p>每一步自动保存。刷新页面继续最近一局；新建对局不会删除旧局。</p>
    </section>
    {error && <div className="error-banner" role="alert">{error}</div>}
    {pending && <div className="pending-banner">上次动作尚未收到确认。<button disabled={busy} onClick={() => void submit(pending)}>重试同一动作</button>
      <button disabled={busy} onClick={() => { localStorage.removeItem(PENDING); setPending(null); }}>保留对局，取消客户端重试</button></div>}
    {!game || !view ? <p>点击“新建冻结模型对局”开始。选择已登记的冻结模型开始；模型不可用时会明确报错。</p> : <>
      <p className="model-banner">对手：{game.model.model_id} · 固定版本 {game.model.checkpoint_sha256.slice(0, 12)} · 确定性行动 · 本局不更新模型</p>
      <section className="resource-strip"><div><span>轮次 / 总督</span><strong>{view.round} / 座位{view.governor + 1}</strong></div><div><span>殖民者 / 殖民船</span><strong>{view.colonist_supply} / {view.colonist_ship}</strong></div><div><span>公共VP / 采石场</span><strong>{view.vp_supply} / {view.quarry_supply}</strong></div><div><span>当前角色</span><strong>{roles[view.current_role ?? ""] ?? "选择角色"}</strong></div></section>
      <section className="role-row">{Object.entries(view.role_doubloon_bonuses).map(([role, bonus]) => <article className={`role-card ${view.role_availability[role] ? "" : "used-role"}`} key={role}><h2>{roles[role]}</h2><p>奖励钱 {bonus} · {view.role_availability[role] ? "可选" : "已选"}</p></article>)}</section>
      <section className="public-board"><div><h3>种植园市场</h3>{view.visible_plantations.map((good, index) => <span className="tile-chip" key={index}>{index + 1}：{goods[good]}</span>)}<h3>商品供应</h3>{Object.entries(view.goods_supply).map(([good, count]) => <span className="tile-chip" key={good}>{goods[good]} {count}</span>)}</div>
        <div><h3>交易所</h3><p>{view.trading_house.map(good => goods[good]).join(" · ") || "空"}</p><h3>货船</h3>{view.cargo_ships.map(ship => <p key={ship.ship_id}>{ship.ship_id + 1}号船：{ship.load}/{ship.capacity} · {ship.good ? goods[ship.good] : "空船"}</p>)}</div></section>
      <section className="action-panel"><h2>{view.game_over ? "对局结束" : game.bot_pending ? `座位${(view.current_actor ?? 0) + 1}模型正在行动…` : "轮到你（座位1）"}</h2>
        {game.micro?.kind === "mayor" && <div><p>逐项分配殖民者：共有{game.micro.total}人，剩余{game.micro.remaining}人。</p><p>{game.micro.targets?.map((target, index) => `${target.label}：${game.micro!.values[index]}/${target.label === "圣胡安" ? "不限" : target.capacity}`).join(" · ")}</p></div>}
        {game.micro?.kind === "storage" && <div><p>逐项选择保留数量，最后确认；未保留的商品将丢弃。</p><p>{game.micro.goods?.map((good, index) => `${good}：保留${game.micro!.values[index]} / 持有${game.micro!.current?.[index]}`).join(" · ")}</p></div>}
        <div className="action-list">{game.actions.map(action => <button key={action.action_id} disabled={busy || Boolean(pending)} onClick={() => void submit({ game_id: game.game_id, request: { request_id: crypto.randomUUID(), decision_seq: game.decision_seq, action_id: action.action_id } })}>{action.label}</button>)}</div>
        {view.game_over && <div>{view.ranking_groups?.map((group, index) => <p key={index}>第{1 + (view.ranking_groups?.slice(0, index).reduce((count, prior) => count + prior.length, 0) ?? 0)}名{group.length > 1 ? "（并列）" : ""}：{group.map(seat => `座位${seat + 1}（${view.final_scores?.[String(seat)]}分）`).join("、")}</p>)}<button disabled={busy} onClick={() => void exportReplay()}>下载完整回放与训练参考记录</button></div>}
      </section>
      <section className="players-grid">{view.players.map(player => <article className={`player-card ${player.seat === view.current_actor ? "active" : ""}`} key={player.seat}>
        <h2>座位{player.seat + 1} · {player.seat === 0 ? "你" : game.model.model_id}{view.governor === player.seat ? " · 总督" : ""}</h2><p>金钱 {player.doubloons} · VP {player.seat === 0 ? player.secret_vp : "隐藏"} · 圣胡安 {player.san_juan_colonists}人</p>
        <p>本轮角色：{roles[player.selected_role ?? ""] ?? "尚未选择"}</p><p>{Object.entries(player.goods).map(([good, count]) => `${goods[good]} ${count}`).join(" · ")}</p>
        <h3>岛屿</h3><p>{player.plantations.map((tile, index) => `${index + 1}.${goods[tile.kind]}（${tile.colonists}人）`).join(" · ") || "无种植园"}</p><p>{player.quarries.map((tile, index) => `采石场${index + 1}（${tile.colonists}人）`).join(" · ")}</p>
        <h3>城市</h3>{player.buildings.map(building => <p key={building.kind}>{buildingNames[building.kind] ?? building.kind} · {building.colonists}人 / {view.building_supply.find(item => item.kind === building.kind)?.capacity ?? "?"}格</p>)}
      </article>)}</section>
      <details><summary>建筑市场（标价不含特权与采石场折扣）</summary><div className="building-market">{view.building_supply.map(item => <p key={item.kind}>{item.name}：剩余{item.count} · {item.cost}钱 · {item.vp}VP · {item.capacity}人</p>)}</div></details>
      <section className="annotation-panel"><h3>给自己的决策添加批注（可选）</h3><select aria-label="批注对应动作" value={commentSeq} onChange={event => setCommentSeq(event.target.value)}><option value="">选择已完成动作</option>{game.human_decisions.map(item => <option key={item.sequence} value={item.sequence}>#{item.sequence} {item.label}</option>)}</select>
        <textarea aria-label="决策批注" maxLength={4000} placeholder="例如：我选市长是为了下轮让工厂投产。" value={comment} onChange={event => setComment(event.target.value)} />
        <button disabled={busy || !comment.trim() || commentSeq === ""} onClick={() => void run(async () => { await api(`/api/human-games/${game.game_id}/annotations`, { request_id: crypto.randomUUID(), decision_seq: Number(commentSeq), text: comment }); setComment(""); await refresh(game.game_id); })}>保存批注</button>
        {game.annotations.map((item, index) => <p key={index}>#{item.sequence}：{item.text}</p>)}</section>
      <section><h3>最近公开事件</h3><ol className="event-list">{view.events.slice().reverse().map((event, index) => <li key={index}>{eventText(event, buildingNames)}</li>)}</ol></section>
    </>}
  </main>;
}
