import { useCallback, useEffect, useRef, useState } from "react";
import { battleApi, BattleApiError, BATTLE_LAST, BATTLE_PENDING, clearAcknowledged, persistPending, readPending, snapshotIsOlder, type PendingRequest } from "./battleClient";
import { type BattleGame, type RegisteredModel, roles, goods, events } from "./battleTypes";
import CorrectionPanel from "./CorrectionPanel";
import "./battle.css";

type Snapshot = BattleGame & { receipt?: { request_id: string; committed: boolean } };
const BASE = "/api/v2/human-games";
const NAVIGATION = "puerto-rico-battle-navigation-v2";
function readNavigation(): { parent_id: string; child_id: string } | null {
  try {
    const saved = JSON.parse(localStorage.getItem(NAVIGATION) ?? "null");
    return saved && typeof saved.parent_id === "string" && typeof saved.child_id === "string" ? saved : null;
  } catch { return null; }
}
const sourceLabel = (value: string) => value === "MODEL" ? "AI" : value === "REFEREE" ? "裁判代录" : value === "SYSTEM" ? "系统" : "真人录入";
function initialPending() { try { return readPending(); } catch { return null; } }

export default function BattlePlay() {
  const [game, setGame] = useState<BattleGame | null>(null);
  const [models, setModels] = useState<RegisteredModel[]>([]);
  const [mode, setMode] = useState<"H1_A3" | "H3_A1">("H1_A3");
  const [names, setNames] = useState(["玩家一", "玩家二", "玩家三", "玩家四"]);
  const [humanSeats, setHumanSeats] = useState([0]);
  const [modelId, setModelId] = useState("F21_r0A");
  const [sessionId, setSessionId] = useState(() => localStorage.getItem(BATTLE_LAST) ?? "");
  const [pending, setPending] = useState<PendingRequest | null>(initialPending);
  const [working, setWorking] = useState("");
  const [error, setError] = useState<string | null>(() => { try { readPending(); return null; } catch (caught) { return String(caught); } });
  const [notice, setNotice] = useState("");
  const [setupOpen, setSetupOpen] = useState(!localStorage.getItem(BATTLE_LAST));
  const [pauseWanted, setPauseWanted] = useState(false);
  const [navigation, setNavigation] = useState(readNavigation);
  const [submitter, setSubmitter] = useState<"HUMAN" | "REFEREE">("REFEREE");
  const [annotation, setAnnotation] = useState("");
  const [annotationSeq, setAnnotationSeq] = useState("");
  const [eventArchive, setEventArchive] = useState<{ game_id: string; events: BattleGame["view"]["events"]; cursor: number; has_more: boolean } | null>(null);
  const [readingEvents, setReadingEvents] = useState(false);
  const generation = useRef(0);
  const mounted = useRef(true);
  const operation = useRef(false);
  const gameRef = useRef<BattleGame | null>(null);
  const pendingRef = useRef(pending);
  const pauseRef = useRef(false);
  const sourceView = Boolean(game && navigation?.parent_id === game.game_id);

  const accept = useCallback((value: BattleGame, token: number) => {
    if (!mounted.current || token !== generation.current) return;
    if (snapshotIsOlder(gameRef.current, value)) return;
    if (gameRef.current?.game_id !== value.game_id) { pauseRef.current = false; setPauseWanted(false); setReadingEvents(false); setEventArchive(null); }
    gameRef.current = value; setGame(value); setSessionId(value.game_id);
    try { localStorage.setItem(BATTLE_LAST, value.game_id); } catch { setNotice("服务已保存对局，但本机无法记住会话编号。请复制保存当前会话编号。"); }
  }, []);
  const refresh = useCallback(async (id: string, token = generation.current) => {
    if (!id) return;
    const value = await battleApi<Snapshot>(BASE + "/" + encodeURIComponent(id));
    if (value.game_id !== id) throw new Error("服务返回的会话身份不符，已停止恢复。");
    accept(value, token);
  }, [accept]);

  useEffect(() => {
    mounted.current = true;
    const token = ++generation.current;
    void battleApi<{ models: RegisteredModel[] }>("/api/v2/models").then(value => {
      if (mounted.current) setModels(value.models);
    }).catch(caught => { if (mounted.current) setError(String(caught.message ?? caught)); });
    const saved = initialPending()?.game_id ?? localStorage.getItem(BATTLE_LAST);
    if (saved) void refresh(saved, token).catch(caught => { if (mounted.current && token === generation.current) setError(String(caught.message ?? caught)); });
    return () => { mounted.current = false; ++generation.current; };
  }, [refresh]);

  const transmit = useCallback(async (saved: PendingRequest) => {
    if (operation.current) return;
    operation.current = true;
    if (saved.path === BASE || saved.path.endsWith("/fork")) { ++generation.current; setReadingEvents(false); }
    const token = generation.current;
    setWorking(saved.kind); setError(null); setNotice("");
    try {
      const value = await battleApi<Snapshot>(saved.path, saved.body);
      if (!value.receipt?.committed || value.receipt.request_id !== saved.body.request_id) {
        throw new Error("服务未确认此请求已保存。待确认记录已保留，请核验或重试。");
      }
      clearAcknowledged(String(saved.body.request_id));
      pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
      accept(value, token);
      if (saved.kind === "新建对局" && mounted.current && token === generation.current) setSetupOpen(false);
    } catch (caught) {
      if (caught instanceof BattleApiError && caught.terminalRejected && caught.requestId === saved.body.request_id) {
        clearAcknowledged(String(saved.body.request_id)); pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
        if (saved.game_id) await refresh(saved.game_id, token).catch(() => undefined);
      }
      if (mounted.current && token === generation.current) {
        if (caught instanceof BattleApiError && caught.terminalRejected && saved.kind === "暂停对局") { pauseRef.current = false; setPauseWanted(false); setNotice("暂停请求被明确拒绝，请刷新核验后重新请求暂停。"); }
        if (caught instanceof BattleApiError && caught.terminalRejected && pauseRef.current && saved.kind !== "暂停对局") { setError(null); setNotice("原请求已被服务明确拒绝，正在保存暂停。"); }
        else setError(caught instanceof Error ? caught.message : "请求失败，待确认记录已保留。");
      }
    } finally {
      operation.current = false;
      if (mounted.current && token === generation.current) setWorking("");
    }
  }, [accept, refresh]);

  const mutate = useCallback(async (kind: string, suffix: string, extra: Record<string, unknown> = {}, target = gameRef.current) => {
    if (operation.current || pendingRef.current || (suffix !== "" && sourceView)) return;
    try {
      if (readPending()) throw new Error("本机仍有待确认请求，请先核验。");
      const body = suffix === "" ? { request_id: crypto.randomUUID(), ...extra } : {
        request_id: crypto.randomUUID(), branch_id: target!.branch_id, revision: target!.revision,
        decision_seq: target!.decision_seq, ...extra,
      };
      const saved: PendingRequest = {
        version: 2, game_id: suffix === "" ? null : target!.game_id,
        path: suffix === "" ? BASE : BASE + "/" + encodeURIComponent(target!.game_id) + suffix,
        kind, body, created_at: new Date().toISOString(),
      };
      persistPending(saved);
      pendingRef.current = saved; setPending(saved);
      await transmit(saved);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "本机保存失败，未发送请求。"); }
  }, [transmit, sourceView]);

  useEffect(() => {
    if (!game || working || pending || error || operation.current || sourceView) return;
    if (pauseWanted && !game.paused) {
      void mutate("暂停对局", "/pause", { submitter: "REFEREE" }); return;
    }
    if (game.view.game_over || !game.bot_pending || game.paused || pauseRef.current) return;
    const timer = setTimeout(() => void mutate("AI计算中", "/advance", { submitter: "SYSTEM" }), 180);
    return () => clearTimeout(timer);
  }, [game, working, pending, error, pauseWanted, sourceView, mutate]);

  const checkPending = async () => {
    const saved = pendingRef.current;
    if (!saved || operation.current) return;
    if (!saved.game_id) { setNotice("新建请求尚无会话编号，请重试同一请求恢复新局。"); return; }
    operation.current = true; setWorking("核验请求"); setError(null);
    const token = generation.current;
    try {
      const value = await battleApi<{ status: string; snapshot?: Snapshot }>(BASE + "/" + encodeURIComponent(saved.game_id) + "/requests/" + encodeURIComponent(String(saved.body.request_id)));
      if (value.status === "COMMITTED" && value.snapshot) {
        clearAcknowledged(String(saved.body.request_id)); pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
        accept(value.snapshot, token); if (mounted.current && token === generation.current) setNotice("请求已保存，已恢复到服务确认的对局。");
      } else if (value.status === "REJECTED") {
        clearAcknowledged(String(saved.body.request_id)); pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
        await refresh(saved.game_id, token); if (mounted.current && token === generation.current) setNotice("服务已持久记录请求被拒绝，已解除待确认状态。");
      } else {
        if (mounted.current && token === generation.current) setNotice("尚未查到已保存的确认（NOT_FOUND）。待确认请求仍保留；重试会使用同一编号。");
      }
    } catch (caught) { if (mounted.current && token === generation.current) setError(caught instanceof Error ? caught.message : "核验失败"); }
    finally { operation.current = false; if (mounted.current && token === generation.current) setWorking(""); }
  };
  const openSession = async (requestedId = sessionId) => {
    if (!requestedId.trim() || working) return;
    if (pendingRef.current && requestedId.trim() !== pendingRef.current.game_id) {
      setError("请先核验当前待确认请求，再切换对局。"); return;
    }
    const token = ++generation.current;
    setError(null); setWorking("恢复对局"); setReadingEvents(false); setEventArchive(null);
    try { await refresh(requestedId.trim(), token); if (mounted.current && token === generation.current) setSetupOpen(false); }
    catch (caught) { if (token === generation.current) setError(caught instanceof Error ? caught.message : "恢复失败"); }
    finally { if (token === generation.current) setWorking(""); }
  };
  const openSource = async (parentId: string) => {
    if (!game || pendingRef.current || operation.current) { setError("请先确认当前请求，再查看来源对局。"); return; }
    const next = { parent_id: parentId, child_id: game.game_id };
    try { localStorage.setItem(NAVIGATION, JSON.stringify(next)); } catch { setNotice("返回链接仅在当前页面保留，请记录修正分支会话编号。"); }
    setNavigation(next);
    await openSession(parentId);
  };
  const requestPause = () => {
    pauseRef.current = true; setPauseWanted(true); if (!pendingRef.current) setError(null);
    setNotice(pendingRef.current ? "已停止本页后续AI派发；当前请求仍待确认，请核验或重试。确认后再保存暂停，服务尚未确认暂停。" : "正在请求暂停，服务确认前尚未暂停。");
  };
  const resume = async () => {
    pauseRef.current = false; setPauseWanted(false);
    await mutate("继续对局", "/resume", { submitter: "REFEREE" });
  };
  const refreshCurrent = async () => {
    if (!game || working) return;
    const token = generation.current; setWorking("刷新对局"); setError(null);
    try { await refresh(game.game_id, token); }
    catch (caught) { if (mounted.current && token === generation.current) setError(caught instanceof Error ? caught.message : "刷新失败"); }
    finally { if (mounted.current && token === generation.current) setWorking(""); }
  };
  const download = async () => {
    if (!game || working) return;
    const token = generation.current;
    try {
      const value = await battleApi<unknown>(BASE + "/" + encodeURIComponent(game.game_id) + "/replay");
      if (!mounted.current || token !== generation.current) return;
      const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
      const link = document.createElement("a"); link.href = url; link.download = game.game_id + ".json"; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (caught) { if (mounted.current && token === generation.current) setError(caught instanceof Error ? caught.message : "导出失败"); }
  };

  const readMoreEvents = async () => {
    if (!game || readingEvents) return;
    const token = generation.current;
    const previous = eventArchive?.game_id === game.game_id ? eventArchive : null;
    setReadingEvents(true);
    try {
      const value = await battleApi<{ events: BattleGame["view"]["events"]; next_seq: number; has_more: boolean }>(BASE + "/" + encodeURIComponent(game.game_id) + "/events?after_seq=" + (previous?.cursor ?? -1) + "&limit=500");
      if (mounted.current && token === generation.current) setEventArchive({ game_id: game.game_id, events: [...(previous?.events ?? []), ...value.events], cursor: value.next_seq, has_more: value.has_more });
    } catch (caught) { if (mounted.current && token === generation.current) setNotice(caught instanceof Error ? caught.message : "读取事件失败"); }
    finally { if (mounted.current && token === generation.current) setReadingEvents(false); }
  };
  const view = game?.view;
  const displayedEvents = eventArchive?.game_id === game?.game_id ? eventArchive?.events ?? [] : view?.events ?? [];
  const expectedHumans = mode === "H1_A3" ? 1 : 3;
  const selectedModel = models.find(item => item.model_id === modelId);
  const locked = Boolean(working || pending);
  const actor = game?.actor ?? view?.current_actor;
  const actorName = actor == null ? "无" : (game?.seat_names[actor] ?? "玩家") + " · 座位" + (actor + 1);
  const status = error ? (pending ? "保存或确认失败 · 已停止推进" : "读取失败 · 已停止推进") : working || (sourceView ? "来源对局 · 只读" : game?.paused ? "已暂停" : game?.view.game_over ? "对局结束" : game?.bot_pending ? "等待AI计算" : "等待真人行动");

  return <main className="battle-shell">
    <header className="battle-header"><div><p className="battle-kicker">PUERTO RICO · 本地四人桌</p><h1>波多黎各</h1></div>
      <nav><button onClick={() => setSetupOpen(!setupOpen)}>{setupOpen ? "收起开局设置" : "新建 / 继续"}</button><a href="/human">旧版单人桌</a><a href="/">随机Bot桌</a></nav>
      <span className={"battle-status " + (error ? "has-error" : game?.paused ? "is-paused" : "")} role="status">{status}</span>
    </header>
    {setupOpen && <section className="battle-setup">
      <div className="battle-setup-heading"><h2>开局设置</h2><span>同一电脑 · 各自计分 · 无需账户</span></div>
      <div className="battle-form-row"><label>对局模式<select aria-label="对局模式" value={mode} onChange={event => { const next = event.target.value as typeof mode; setMode(next); setHumanSeats(next === "H1_A3" ? [0] : [0, 1, 2]); }}><option value="H1_A3">1真人 ＋ 3AI</option><option value="H3_A1">3真人 ＋ 1AI</option></select></label>
        <label>AI模型<select aria-label="AI模型" value={modelId} onChange={event => setModelId(event.target.value)}>{models.length ? models.map(model => <option key={model.model_id} value={model.model_id} disabled={model.available === false}>{model.label ?? model.name ?? model.model_id}{model.available === false ? " · 不可用" : ""}</option>) : <option value="F21_r0A">F21 r0A · 等待模型目录</option>}</select></label>
        <p>新局冻结所选权重；继续旧局沿用旧局模型。</p></div>
      <div className="battle-seat-setup">{names.map((name, seat) => <div key={seat}><span className={"seat-badge seat-" + seat}>座位{seat + 1}</span><input aria-label={"座位" + (seat + 1) + "姓名"} maxLength={40} value={name} onChange={event => setNames(names.map((value, index) => index === seat ? event.target.value : value))} /><select aria-label={"座位" + (seat + 1) + "类型"} value={humanSeats.includes(seat) ? "HUMAN" : "MODEL"} onChange={event => setHumanSeats(event.target.value === "HUMAN" ? [...humanSeats, seat].sort() : humanSeats.filter(value => value !== seat))}><option value="HUMAN">真人</option><option value="MODEL">AI</option></select></div>)}</div>
      {humanSeats.length !== expectedHumans && <p className="battle-warning">本模式需要{expectedHumans}个真人座位，目前为{humanSeats.length}个。</p>}
      {selectedModel?.available === false && <p className="battle-warning">{selectedModel.reason ?? "该模型当前不可用，请核验后再开局。"}</p>}
      <div className="battle-form-row"><button className="battle-primary" disabled={locked || !selectedModel || selectedModel.available === false || humanSeats.length !== expectedHumans || names.some(value => !value.trim())} onClick={() => void mutate("新建对局", "", { mode, human_seats: humanSeats, seat_names: names.map(value => value.trim()), model_id: modelId })}>创建新对局</button>
        <label>继续会话<input aria-label="继续会话编号" value={sessionId} onChange={event => setSessionId(event.target.value)} placeholder="粘贴会话编号" /></label><button disabled={Boolean(working) || !sessionId} onClick={() => void openSession()}>恢复 / 刷新</button></div>
    </section>}
    {error && <div className="battle-alert" role="alert">{error}</div>}
    {notice && <p className="battle-notice">{notice}</p>}
    {pending && <section className="battle-pending"><strong>待确认：{pending.kind}</strong><span>请求已保存在本机，确认前停止新操作。</span><code>{String(pending.body.request_id).slice(0, 16)}</code><button disabled={Boolean(working)} onClick={() => void transmit(pending)}>重试同一请求</button><button disabled={Boolean(working)} onClick={() => void checkPending()}>核验保存状态</button></section>}
    {!game || !view ? <section className="battle-empty"><h2>准备好开一局</h2><p>选择座位和模型开始。棋盘与筹码VP公开；未来农田保持隐藏。</p></section> : <>
      <section className="battle-session-line"><span>{game.mode === "H1_A3" ? "1真人 + 3AI" : "3真人 + 1AI"}</span><span>筹码VP公开 · OPEN_VP</span><span>{game.model.model_id} · {game.model.checkpoint_sha256.slice(0, 12)}</span><span title={game.game_id}>会话 {game.game_id}</span><span>分支 {game.branch_id} · #{game.decision_seq}</span>{game.parent && <span>修正分支 · 原历史保留</span>}{typeof game.parent?.game_id === "string" && <button disabled={locked} onClick={() => void openSource(String(game.parent!.game_id))}>查看来源对局</button>}</section>
      {sourceView && navigation && <section className="battle-pending"><strong>来源对局只读查看</strong><span>不会在此派发AI或改动原局。历史编号属于当前来源分支。</span><button disabled={locked} onClick={() => void openSession(navigation.child_id)}>返回修正分支</button><code>{navigation.child_id}</code></section>}
      <section className="battle-resources"><div>轮次<strong>{view.round}</strong></div><div>总督<strong>{game.seat_names[view.governor]} · {view.governor + 1}席</strong></div><div>殖民者供应<strong>{view.colonist_supply}</strong></div><div>殖民船<strong>{view.colonist_ship}</strong></div><div>公共VP<strong>{view.vp_supply}</strong></div><div>采石场<strong>{view.quarry_supply}</strong></div></section>
      <section className="battle-roles" aria-label="角色牌">{Object.entries(view.role_doubloon_bonuses).map(([role, bonus]) => <div key={role} className={(view.role_availability[role] ? "" : "is-used ") + (view.current_role === role ? "is-current" : "")}><strong>{roles[role] ?? role}</strong><span>钱 {bonus} · {view.role_availability[role] ? "可选" : "已选"}</span></div>)}</section>
      <section className="battle-public">
        <div><h2>农田市场</h2><div className="battle-chips">{view.visible_plantations.map((good, index) => <span key={index}>{index + 1} {goods[good] ?? good}</span>)}</div><small>未来农田与牌堆顺序隐藏</small></div>
        <div><h2>商品供应</h2><div className="battle-chips">{Object.entries(view.goods_supply).map(([good, count]) => <span key={good}>{goods[good] ?? good} <b>{count}</b></span>)}</div></div>
        <div><h2>交易所</h2><div className="battle-chips">{view.trading_house.length ? view.trading_house.map((good, index) => <span key={index}>{goods[good] ?? good}</span>) : <span>空 · 0/4</span>}</div></div>
        <div><h2>货船</h2><div className="battle-ships">{view.cargo_ships.map(ship => <div key={ship.ship_id}><b>{ship.load}/{ship.capacity}</b><span>{ship.good ? goods[ship.good] ?? ship.good : "空船"}</span><meter min={0} max={ship.capacity} value={ship.load} /></div>)}</div></div>
      </section>
      <section className="battle-action-bar" aria-label="当前行动">
        <div className="battle-action-heading"><div><span className="battle-kicker">{roles[view.current_role ?? ""] ?? "选择角色"}</span><h2>{view.game_over ? "对局结束" : "行动：" + actorName}</h2></div>
          <div className="battle-actions-meta">{game.mode === "H3_A1" && !game.bot_pending && !game.paused && <label>录入来源<select aria-label="录入来源" value={submitter} onChange={event => setSubmitter(event.target.value as typeof submitter)}><option value="REFEREE">裁判代录</option><option value="HUMAN">本人录入</option></select></label>}{(!view.game_over || game.mode === "H3_A1") && <button disabled={sourceView || (game.paused ? locked : pauseWanted)} onClick={() => game.paused ? void resume() : requestPause()}>{game.paused ? "手动继续对局" : pauseWanted ? "等待暂停确认" : "暂停 / 裁判修正"}</button>}</div></div>
        {game.paused ? <p className="battle-warning">对局已暂停。可核验棋盘和历史；修正分支创建后仍需手动继续。</p> : game.bot_pending ? <p>AI按本局冻结模型计算，完成后自动保存。可请求暂停。</p> : <p>本次提交归属 <strong>{actorName}</strong> · {game.mode === "H3_A1" ? sourceLabel(submitter) : "真人录入"}，共用电脑不核验实际点击者身份。</p>}
        {game.micro && <div className="battle-micro"><strong>{game.micro.kind === "mayor" ? "殖民者分配" : "仓储选择"}</strong>{game.micro.kind === "mayor" ? <><span>总计{game.micro.total}人 · 剩余{game.micro.remaining}人</span><div>{game.micro.targets?.map((target, index) => <span className={index === game.micro!.index ? "is-current" : ""} key={index}>{target.label} {game.micro!.values[index] ?? 0}/{target.label === "圣胡安" ? "不限" : target.capacity}</span>)}</div></> : <div>{game.micro.goods?.map((good, index) => <span className={index === game.micro!.index ? "is-current" : ""} key={good}>{goods[good] ?? good}：保留{game.micro!.values[index] ?? 0}/{game.micro!.current?.[index]}</span>)}</div>}<small>按目标选择数量；最后确认完整方案。</small></div>}
        <div className="battle-legal-actions">{game.actions.map(action => <button className="battle-primary" key={action.action_id} disabled={locked || sourceView || game.paused || pauseWanted} onClick={() => void mutate("提交行动", "/actions", { actor, action_id: action.action_id, submitter: game.mode === "H3_A1" ? submitter : "HUMAN" })}>{action.label}</button>)}</div>
      </section>
      <section className="battle-players">{view.players.map(player => {
        const buildingVP = player.buildings.reduce((sum, building) => sum + (view.building_supply.find(item => item.kind === building.kind)?.vp ?? 0), 0);
        return <article className={"battle-player seat-" + player.seat + (player.seat === actor ? " is-active" : "")} key={player.seat}><div className="battle-player-heading"><div><span className="seat-badge">座位{player.seat + 1} · {game.seat_sources[player.seat] === "MODEL" ? "AI" : "真人"}{view.governor === player.seat ? " · 总督" : ""}</span><h2>{game.seat_names[player.seat] ?? player.name}</h2></div><span>{roles[player.selected_role ?? ""] ?? "未选角色"}</span></div>
          <div className="battle-player-stats"><span>钱 <b>{player.doubloons}</b></span><span>筹码VP <b>{player.secret_vp ?? "—"}</b></span><span>建筑基础VP <b>{buildingVP}</b></span><span>圣胡安 <b>{player.san_juan_colonists}</b></span></div>
          <div className="battle-goods">{Object.entries(player.goods).map(([good, count]) => <span key={good} className={count ? "" : "is-zero"}>{goods[good] ?? good} <b>{count}</b></span>)}</div>
          <div className="battle-island"><h3>岛屿 · {player.plantations.length + player.quarries.length}/12</h3><div className="battle-tile-grid">{player.plantations.map((tile, index) => <span key={"p" + index}>{goods[tile.kind] ?? tile.kind}<b>{tile.colonists}/1</b></span>)}{player.quarries.map((tile, index) => <span key={"q" + index}>采石场<b>{tile.colonists}/1</b></span>)}{!player.plantations.length && !player.quarries.length && <small>空岛屿</small>}</div></div>
          <div className="battle-city"><h3>城市 · {player.buildings.reduce((sum, building) => sum + (view.building_supply.find(item => item.kind === building.kind)?.city_spaces ?? 1), 0)}/12</h3><div className="battle-tile-grid">{player.buildings.map(building => <span key={building.kind}>{view.building_supply.find(item => item.kind === building.kind)?.name ?? building.kind}<b>{building.colonists}/{view.building_supply.find(item => item.kind === building.kind)?.capacity ?? "?"}</b></span>)}{!player.buildings.length && <small>尚无建筑</small>}</div></div>
        </article>;
      })}</section>
      {view.game_over && <section className="battle-results"><h2>最终得分</h2>{view.ranking_groups?.map((group, index) => <p key={index}>第{1 + (view.ranking_groups?.slice(0, index).reduce((sum, item) => sum + item.length, 0) ?? 0)}名{group.length > 1 ? "（并列）" : ""}：{group.map(seat => (game.seat_names[seat] ?? "座位" + (seat + 1)) + " " + view.final_scores?.[String(seat)] + "分").join("、")}</p>)}</section>}
      {game.paused && game.mode === "H3_A1" && !sourceView && <CorrectionPanel key={game.game_id + ":" + game.revision} game={game} locked={locked} onFork={extra => mutate("创建修正分支", "/fork", extra)} />}
      <details className="battle-market" open><summary>建筑市场 · 标价未扣特权与采石场折扣</summary><div>{view.building_supply.map(item => <span key={item.kind} className={item.count ? "" : "is-zero"}><b>{item.name}</b><small>余{item.count} · 钱{item.cost} · VP{item.vp} · {item.capacity}人</small></span>)}</div></details>
      <div className="battle-bottom"><section><h2>公开事件</h2><button disabled={readingEvents} onClick={() => void readMoreEvents()}>{readingEvents ? "读取历史中…" : eventArchive?.game_id === game.game_id ? eventArchive.has_more ? "继续读取历史事件" : "读取新增事件" : "从头读取完整事件"}</button><small> {eventArchive?.game_id === game.game_id ? "历史已读" : "最近"} {displayedEvents.length}条</small><ol className="battle-event-list">{displayedEvents.slice().reverse().map((event, index) => <li key={index}><b>{event.actor == null ? "公共" : game.seat_names[event.actor]}</b> {events[event.event_type] ?? event.event_type} {Object.entries(event).filter(([key]) => ["amount", "quantity", "cost_paid", "bonus_collected", "victory_points", "good", "role", "building"].includes(key)).map(([, value]) => typeof value === "string" ? goods[value] ?? roles[value] ?? view.building_supply.find(item => item.kind === value)?.name ?? value : String(value)).join(" · ")}</li>)}</ol></section>
        <section><h2>决策批注</h2><select aria-label="批注对应动作" value={annotationSeq} onChange={event => setAnnotationSeq(event.target.value)}><option value="">选择已保存的真人动作</option>{game.human_decisions.map(item => <option key={item.sequence} value={item.sequence}>#{item.sequence} · {item.actor == null ? "" : game.seat_names[item.actor] + " · "}{item.label}</option>)}</select><textarea aria-label="决策批注" maxLength={4000} placeholder="记录思路，批注不改变棋盘或自动作为训练数据。" value={annotation} onChange={event => setAnnotation(event.target.value)} /><button disabled={locked || sourceView || !annotation.trim() || annotationSeq === ""} onClick={() => void mutate("保存批注", "/annotations", { target_seq: Number(annotationSeq), text: annotation.trim(), submitter: game.mode === "H3_A1" ? submitter : "HUMAN" }).then(() => { if (!pendingRef.current) setAnnotation(""); })}>保存批注</button><div>{game.annotations.map((item, index) => <p key={index}>#{item.target_seq ?? item.sequence} {item.text}</p>)}</div></section></div>
      <footer className="battle-footer"><span>每步自动保存 · AI输入保持原观察边界 · 对局不会自动用于训练</span><button disabled={Boolean(working)} onClick={() => void download()}>导出对局记录</button><a href={BASE + "/" + encodeURIComponent(game.game_id) + "/replay.jsonl"} download>下载JSONL</a><button disabled={Boolean(working)} onClick={() => void refreshCurrent()}>刷新当前局</button></footer>
    </>}
    <span className="battle-storage-note" data-pending-storage={BATTLE_PENDING} />
  </main>;
}
