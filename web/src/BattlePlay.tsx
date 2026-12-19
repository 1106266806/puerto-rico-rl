import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { battleApi, BattleApiError, BATTLE_EXITED, BATTLE_LAST, BATTLE_NAVIGATION, BATTLE_PENDING, clearAcknowledged, persistPending, readPending, resetBrowserSaves, snapshotIsOlder, type PendingRequest } from "./battleClient";
import { type BattleGame, type CaptainStorage, type ColonistAllocation, type RegisteredModel, type CompletedAction, type NamedAction, roles, goods } from "./battleTypes";
import CorrectionPanel from "./CorrectionPanel";
import MayorAllocationEditor, { mayorDraftIdentity, type MayorPlacements, type MayorStation, type MayorStationFor } from "./MayorAllocationEditor";
import CaptainStorageEditor, { captainDraftIdentity } from "./CaptainStorageEditor";
import BattleSharedBoard, { boardAreaId, boardAreaNames } from "./BattleSharedBoard";
import { BuildingIcon, CropIcon, QuarryIcon, WorkerIcon } from "./BattleIcons";
import { actionPresentation, MAX_AI_MICRO_REQUESTS, PLAYBACK_SPEED_KEY, PLAYBACK_SPEEDS, publicEventText, readPlaybackSpeed, tradeEffectText } from "./battlePresentation";
import "./battle.css";
import Tabletop from "./Tabletop";
import "./tableHost.css";

type MutationReceipt = { request_id: string; committed: boolean; micro_step?: boolean; semantic_action?: Record<string, unknown> | null; semantic_complete?: boolean };
type Snapshot = BattleGame & { receipt?: MutationReceipt };
const BASE = "/api/v2/human-games";
const DEFAULT_MODEL = "evolver-1.52";
const NAVIGATION = BATTLE_NAVIGATION;
const PORTABLE = import.meta.env.VITE_PORTABLE_BATTLE === "1";
resetBrowserSaves(import.meta.env.VITE_LOCAL_BATTLE_RESET);
function readNavigation(): { parent_id: string; child_id: string } | null {
  try {
    const saved = JSON.parse(localStorage.getItem(NAVIGATION) ?? "null");
    return saved && typeof saved.parent_id === "string" && typeof saved.child_id === "string" ? saved : null;
  } catch { return null; }
}
const sourceLabel = (value: string) => value === "MODEL" ? "AI" : value === "REFEREE" ? "裁判代录" : value === "SYSTEM" ? "系统" : "真人录入";
function initialPending() { try { return readPending(); } catch { return null; } }

function WorksiteTile({ targetId, label, icon, workers, capacity, station }: {
  targetId: string; label: string; icon: ReactNode; workers: number; capacity?: number; station?: MayorStation;
}) {
  const shown = station?.amount ?? workers;
  const slots = station?.capacity ?? capacity;
  const countLabel = `${station ? "草稿上工" : "已上工"} ${shown} 人`;
  return <div className={"battle-worksite-tile" + (station ? " is-editing" : "")} data-target-id={targetId} data-staffed={shown > 0}>
    <div className="battle-icon-label">{icon}<span>{label}</span></div>
    <div className="battle-worksite-summary">
      <span className="battle-worker-count" role="img" aria-label={slots == null ? countLabel : `${countLabel}，容量 ${slots} 人`}>
        {shown > 0 && <WorkerIcon />}{shown}/{slots ?? "?"}
      </span>
      {station && <small>原有 {workers}</small>}
    </div>
    {station?.controls}
  </div>;
}

function BattleSeatPanel({ game, sourceView, expanded, setExpanded, allocation, mayorIdentity, storage, storageIdentity, locked, onAllocation, onStorage }: {
  game: BattleGame; sourceView: boolean; expanded: boolean; setExpanded: (expanded: boolean) => void;
  allocation: ColonistAllocation | null; mayorIdentity: string | null; locked: boolean;
  storage: CaptainStorage | null; storageIdentity: string | null;
  onAllocation: (placements: MayorPlacements) => Promise<boolean>;
  onStorage: (kept: number[]) => Promise<boolean>;
}) {
  const toggle = useRef<HTMLButtonElement>(null);
  const { view } = game;
  const buildings = new Map(view.building_supply.map(item => [item.kind, item]));
  const editingSeat = allocation?.actor ?? storage?.actor;
  const players = editingSeat != null ? view.players.slice().sort((left, right) =>
    Number(right.seat === editingSeat) - Number(left.seat === editingSeat)) : view.players;

  return <aside className="battle-seat-panel" data-expanded={expanded} data-mayor-editing={Boolean(allocation)} data-storage-editing={Boolean(storage)} aria-labelledby="battle-seats-title" onKeyDown={event => {
    if (event.key === "Escape" && expanded) {
      setExpanded(false);
      toggle.current?.focus();
    }
  }}>
    <button ref={toggle} className="battle-seat-toggle" aria-expanded={expanded} aria-controls="battle-seats" onClick={() => setExpanded(!expanded)}>
      {expanded ? "收起玩家信息" : "查看四席玩家"}
    </button>
    <section id="battle-seats" aria-labelledby="battle-seats-title">
      <div className="battle-section-heading">
        <h2 id="battle-seats-title">玩家棋盘</h2>
        <small>{allocation ? "当前分配席的工位显示草稿" : storage ? "在当前玩家的货物区勾选" : "金框与人形标记表示已上工"}</small>
      </div>
      <div className="battle-players">{players.map(player => {
        const active = player.seat === game.actor;
        const editing = allocation?.actor === player.seat;
        const choosingStorage = storage != null && storageIdentity != null && storage.actor === player.seat;
        const buildingVP = player.buildings.reduce((sum, building) => sum + (buildings.get(building.kind)?.vp ?? 0), 0);
        const citySlots = player.buildings.reduce((sum, building) => sum + (buildings.get(building.kind)?.city_spaces ?? 1), 0);
        const staffed = [...player.plantations, ...player.quarries, ...player.buildings].filter(tile => tile.colonists > 0).length;
        const lastAction = game.last_actions?.[player.seat];
        const islandSlots = player.plantations.length + player.quarries.length;
        const worksites = (stationFor?: MayorStationFor) => <>
          <h4>岛屿{stationFor && ` ${islandSlots}/12`}</h4>
          <div className="battle-tile-grid">
            {player.plantations.map((tile, index) => <WorksiteTile key={"p" + index} targetId={"plantation:" + index} label={goods[tile.kind] ?? tile.kind} icon={<CropIcon kind={tile.kind} />} workers={tile.colonists} capacity={1} station={stationFor?.("plantation:" + index)} />)}
            {player.quarries.map((tile, index) => <WorksiteTile key={"q" + index} targetId={"quarry:" + index} label="采石场" icon={<QuarryIcon />} workers={tile.colonists} capacity={1} station={stationFor?.("quarry:" + index)} />)}
            {!islandSlots && <small>空岛屿</small>}
          </div>
          <h4>城市{stationFor && ` ${citySlots}/12`}</h4>
          <div className="battle-tile-grid battle-city">
            {player.buildings.map((building, index) => <WorksiteTile key={building.kind} targetId={"building:" + index} label={buildings.get(building.kind)?.name ?? building.kind} icon={<BuildingIcon kind={building.kind} />} workers={building.colonists} capacity={buildings.get(building.kind)?.capacity} station={stationFor?.("building:" + index)} />)}
            {!player.buildings.length && <small>尚无建筑</small>}
          </div>
        </>;
        return <article className={"battle-player seat-" + player.seat + (active ? " is-active" : "") + (editing ? " is-mayor-editing" : "") + (choosingStorage ? " is-storage-editing" : "")} key={player.seat}>
          <div className="battle-player-heading">
            <div>
              <span className="seat-badge">座位{player.seat + 1} · {game.seat_sources[player.seat] === "MODEL" ? "AI" : "真人"}{view.governor === player.seat ? " · 总督" : ""}</span>
              <h3 title={game.seat_names[player.seat] ?? player.name}>{game.seat_names[player.seat] ?? player.name}</h3>
            </div>
            <div className="battle-seat-state">
              {active && <strong>{game.paused || sourceView ? "当前席" : "行动中"}</strong>}
              <span>{roles[player.selected_role ?? ""] ?? "未选角色"}</span>
            </div>
          </div>
          <div className="battle-player-stats">
            <span>金币 <b>{player.doubloons}</b></span>
            <span>筹码 VP <b>{player.secret_vp ?? "—"}</b></span>
            <span title="建筑基础胜利点">建筑 VP <b>{buildingVP}</b></span>
            <span title="圣胡安待命殖民者">待命 <b>{player.san_juan_colonists}</b></span>
          </div>
          {choosingStorage ? <CaptainStorageEditor key={storageIdentity + ":" + storage.index} identity={storageIdentity} storage={storage} locked={locked} onSubmit={onStorage} /> :
            <div className="battle-goods">{Object.entries(player.goods).map(([good, count]) => <span key={good} className={count ? "" : "is-zero"}><CropIcon kind={good} /><span>{goods[good] ?? good}</span><b>{count}</b></span>)}</div>}
          {lastAction ? <details className="battle-last-action">
              <summary>上一步：{lastAction.label}</summary>
              <small>第{lastAction.round}轮 · {roles[lastAction.role ?? ""] ?? "选择角色"} · {lastAction.source === "MODEL" ? "AI" : sourceLabel(lastAction.submitter)}</small>
              <ul>{actionPresentation(lastAction, game.seat_names, view).map((line, index) => <li key={index}>{line}</li>)}</ul>
            </details> : <div className="battle-last-action">上一步：尚无已完成行动</div>}
          {editing ? <MayorAllocationEditor key={mayorIdentity} game={game} allocation={allocation} locked={locked} readOnly={sourceView} onSubmit={onAllocation}>{worksites}</MayorAllocationEditor> : <details className="battle-seat-worksites">
            <summary>
              岛屿 {islandSlots}/12 · 城市 {citySlots}/12
              {staffed > 0 && <span className="battle-staffed-total"><WorkerIcon />{staffed} 处已上工</span>}
            </summary>
            <small>数字为已上工人数／容量</small>
            {worksites()}
          </details>}
        </article>;
      })}</div>
    </section>
  </aside>;
}

export default function BattlePlay() {
  const [game, setGame] = useState<BattleGame | null>(null);
  const [seatDrawer, setSeatDrawer] = useState<{ scope: string; expanded: boolean } | null>(null);
  const [models, setModels] = useState<RegisteredModel[]>([]);
  const [mode, setMode] = useState<"H1_A3" | "H3_A1">("H1_A3");
  const [names, setNames] = useState(["玩家一", "玩家二", "玩家三", "玩家四"]);
  const [humanSeats, setHumanSeats] = useState([0]);
  const [modelId, setModelId] = useState(DEFAULT_MODEL);
  const [sessionId, setSessionId] = useState(() => localStorage.getItem(BATTLE_LAST) ?? "");
  const [exitedId, setExitedId] = useState(() => localStorage.getItem(BATTLE_EXITED));
  const [pending, setPending] = useState<PendingRequest | null>(initialPending);
  const [working, setWorking] = useState("");
  const [error, setError] = useState<string | null>(() => { try { readPending(); return null; } catch (caught) { return String(caught); } });
  const [notice, setNotice] = useState("");
  const [classic, setClassic] = useState(false);
  const [editorHidden, setEditorHidden] = useState("");
  const [setupOpen, setSetupOpen] = useState(!localStorage.getItem(BATTLE_LAST));
  const [pauseWanted, setPauseWanted] = useState(false);
  const [navigation, setNavigation] = useState(readNavigation);
  const [submitter, setSubmitter] = useState<"HUMAN" | "REFEREE">("REFEREE");
  const [annotation, setAnnotation] = useState("");
  const [annotationSeq, setAnnotationSeq] = useState("");
  const [eventArchive, setEventArchive] = useState<{ game_id: string; events: BattleGame["view"]["events"]; cursor: number; has_more: boolean } | null>(null);
  const [readingEvents, setReadingEvents] = useState(false);
  const [automatic, setAutomatic] = useState(false);
  const [stepRequested, setStepRequested] = useState(false);
  const [playbackSpeed, setPlaybackSpeed] = useState(readPlaybackSpeed);
  const [cooldownUntil, setCooldownUntil] = useState(0);
  const [pageVisible, setPageVisible] = useState(() => document.visibilityState !== "hidden");
  const [groupActive, setGroupActive] = useState(false);
  const [presentation, setPresentation] = useState<{ action: CompletedAction; lines: string[]; revealed: number } | null>(null);
  const generation = useRef(0);
  const mounted = useRef(true);
  const operation = useRef(false);
  const gameRef = useRef<BattleGame | null>(null);
  const pendingRef = useRef(pending);
  const pauseRef = useRef(false);
  const automaticRef = useRef(false);
  const stepRef = useRef(false);
  const playbackEpoch = useRef(0);
  const speedRef = useRef(playbackSpeed);
  const lastCompleteAt = useRef(0);
  const groupRequests = useRef(0);
  const correctionDraft = useRef(false);
  const trackCorrectionDraft = useCallback((dirty: boolean) => { correctionDraft.current = dirty; }, []);
  const sourceView = Boolean(game && navigation?.parent_id === game.game_id);

  const pausePlayback = useCallback(() => {
    ++playbackEpoch.current; automaticRef.current = false; stepRef.current = false;
    setAutomatic(false); setStepRequested(false);
    setPresentation(current => current ? { ...current, revealed: current.lines.length } : null);
  }, []);
  const startPlayback = () => {
    if (operation.current || document.visibilityState === "hidden") return;
    ++playbackEpoch.current; automaticRef.current = true; stepRef.current = false;
    setAutomatic(true); setStepRequested(false); setNotice("");
  };
  const requestOneAction = () => {
    if (document.visibilityState === "hidden" || operation.current || pendingRef.current) return;
    ++playbackEpoch.current; automaticRef.current = false; stepRef.current = true;
    setAutomatic(false); setStepRequested(true); setCooldownUntil(0); setNotice("");
    setPresentation(current => current ? { ...current, revealed: current.lines.length } : null);
  };
  const changeSpeed = (seconds: number) => {
    if (!PLAYBACK_SPEEDS.some(value => value === seconds)) return;
    speedRef.current = seconds; setPlaybackSpeed(seconds);
    if (lastCompleteAt.current) setCooldownUntil(lastCompleteAt.current + seconds * 1000);
    try {
      localStorage.setItem(PLAYBACK_SPEED_KEY, String(seconds));
      if (localStorage.getItem(PLAYBACK_SPEED_KEY) !== String(seconds)) throw new Error("readback");
    } catch { setNotice("速度已在当前页面更改，本机未能保存此偏好。"); }
  };
  useEffect(() => {
    const visibility = () => {
      const visible = document.visibilityState !== "hidden"; setPageVisible(visible);
      if (!visible) { pausePlayback(); setNotice("页面已转入后台，播放已暂停。在途请求仍会核验保存，回到页面后需主动继续。"); }
    };
    const leaving = () => pausePlayback();
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("pagehide", leaving);
    return () => { document.removeEventListener("visibilitychange", visibility); window.removeEventListener("pagehide", leaving); };
  }, [pausePlayback]);
  useEffect(() => {
    if (!automatic || !pageVisible || !presentation || presentation.revealed >= presentation.lines.length) return;
    const epoch = playbackEpoch.current;
    const timer = setTimeout(() => {
      if (epoch === playbackEpoch.current && automaticRef.current && document.visibilityState !== "hidden") {
        setPresentation(current => current ? { ...current, revealed: Math.min(current.lines.length, current.revealed + 1) } : null);
      }
    }, playbackSpeed * 1000 / Math.max(1, presentation.lines.length));
    return () => clearTimeout(timer);
  }, [automatic, pageVisible, presentation, playbackSpeed]);
  const accept = useCallback((value: BattleGame, token: number) => {
    if (!mounted.current || token !== generation.current) return false;
    if (snapshotIsOlder(gameRef.current, value)) return false;
    if (gameRef.current?.game_id !== value.game_id) { pauseRef.current = false; setPauseWanted(false); setReadingEvents(false); setEventArchive(null); pausePlayback(); setPresentation(null); setCooldownUntil(0); groupRequests.current = 0; setGroupActive(false); }
    if (value.paused) pausePlayback();
    gameRef.current = value; setGame(value); setSessionId(value.game_id);
    try {
      localStorage.setItem(BATTLE_LAST, value.game_id);
      localStorage.removeItem(BATTLE_EXITED);
      setExitedId(null);
    } catch { setNotice("服务已保存对局，但本机无法记住会话编号。请复制保存当前会话编号。"); }
    return true;
  }, [pausePlayback]);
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
      if (mounted.current) {
        setModels(value.models);
        setModelId(current => value.models.some(model => model.model_id === current) ? current
          : value.models.find(model => model.default)?.model_id ?? value.models[0]?.model_id ?? DEFAULT_MODEL);
      }
    }).catch(caught => { if (mounted.current) setError(String(caught.message ?? caught)); });
    const last = localStorage.getItem(BATTLE_LAST);
    const saved = initialPending()?.game_id ?? (last !== localStorage.getItem(BATTLE_EXITED) ? last : null);
    if (saved) void refresh(saved, token).catch(caught => { if (mounted.current && token === generation.current) setError(String(caught.message ?? caught)); });
    return () => { mounted.current = false; ++generation.current; };
  }, [refresh]);

  const processCommittedReceipt = useCallback((value: BattleGame, receipt: MutationReceipt, animate: boolean) => {
    const complete = receipt.semantic_complete === true || (receipt.micro_step === false && receipt.semantic_action != null);
    if (complete) {
      groupRequests.current = 0; setGroupActive(false); stepRef.current = false; setStepRequested(false);
      lastCompleteAt.current = Date.now(); setCooldownUntil(lastCompleteAt.current + speedRef.current * 1000);
      if (value.last_completed_action) {
        const lines = actionPresentation(value.last_completed_action, value.seat_names, value.view);
        setPresentation({ action: value.last_completed_action, lines, revealed: animate && automaticRef.current ? 1 : lines.length });
      } else setPresentation(null);
    } else if (receipt.micro_step === true) {
      ++groupRequests.current; setGroupActive(true);
    }
    return complete;
  }, []);
  const transmit = useCallback(async (saved: PendingRequest) => {
    if (operation.current) return false;
    operation.current = true;
    if (saved.path === BASE || saved.path.endsWith("/fork")) { ++generation.current; setReadingEvents(false); }
    const token = generation.current;
    const playToken = playbackEpoch.current;
    setWorking(saved.kind); setError(null); setNotice("");
    try {
      const value = await battleApi<Snapshot>(saved.path, saved.body);
      if (!value.receipt?.committed || value.receipt.request_id !== saved.body.request_id) {
        throw new Error("服务未确认此请求已保存。待确认记录已保留，请核验或重试。");
      }
      clearAcknowledged(String(saved.body.request_id));
      pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
      const isCurrent = mounted.current && token === generation.current;
      const enableNewGame = saved.path === BASE && isCurrent && playToken === playbackEpoch.current && document.visibilityState !== "hidden" && !value.paused;
      const accepted = accept(value, token);
      if (isCurrent && accepted) {
        const complete = processCommittedReceipt(value, value.receipt, true);
        if (saved.path.endsWith("/advance") && !complete && value.receipt.micro_step !== true) {
          throw new Error("AI回执缺少完整动作或微动作标记，已停止后续派发。");
        }
        if (saved.kind === "新建对局") setSetupOpen(false);
        if (enableNewGame) {
          lastCompleteAt.current = Date.now(); setCooldownUntil(lastCompleteAt.current + speedRef.current * 1000);
          automaticRef.current = true; stepRef.current = false; setAutomatic(true); setStepRequested(false);
        }
      }
      return Boolean(isCurrent && accepted);
    } catch (caught) {
      if (caught instanceof BattleApiError && caught.terminalRejected && caught.requestId === saved.body.request_id) {
        clearAcknowledged(String(saved.body.request_id)); pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
        if (saved.game_id) await refresh(saved.game_id, token).catch(() => undefined);
      }
      if (mounted.current && token === generation.current) {
        pausePlayback();
        if (caught instanceof BattleApiError && caught.terminalRejected && saved.kind === "暂停对局") { pauseRef.current = false; setPauseWanted(false); setNotice("暂停请求被明确拒绝，请刷新核验后重新请求暂停。"); }
        if (caught instanceof BattleApiError && caught.terminalRejected && pauseRef.current && saved.kind !== "暂停对局") { setError(null); setNotice("原请求已被服务明确拒绝，正在保存暂停。"); }
        else setError(caught instanceof Error ? caught.message : "请求失败，待确认记录已保留。");
      }
      return false;
    } finally {
      operation.current = false;
      if (mounted.current && token === generation.current) setWorking("");
    }
  }, [accept, refresh, pausePlayback, processCommittedReceipt]);

  const mutate = useCallback(async (kind: string, suffix: string, extra: Record<string, unknown> = {}, target = gameRef.current) => {
    if (operation.current || pendingRef.current || (suffix !== "" && sourceView)) return false;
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
      return await transmit(saved);
    } catch (caught) { pausePlayback(); setError(caught instanceof Error ? caught.message : "本机保存失败，未发送请求。"); return false; }
  }, [transmit, sourceView, pausePlayback]);

  useEffect(() => {
    if (!game || working || pending || error || operation.current || sourceView) return;
    if (pauseWanted && !game.paused) {
      void mutate("暂停对局", "/pause", { submitter: "REFEREE" }); return;
    }
    if (game.view.game_over || !game.bot_pending || game.paused || pauseRef.current || !pageVisible || (!automatic && !stepRequested)) return;
    if (groupRequests.current >= MAX_AI_MICRO_REQUESTS) {
      pausePlayback(); setError("AI完整行动超过26个已确认微步骤，已停止派发。请保留对局核验。"); return;
    }
    if (presentation && presentation.revealed < presentation.lines.length) return;
    const epoch = playbackEpoch.current;
    const delay = groupRequests.current > 0 ? 0 : Math.max(0, cooldownUntil - Date.now());
    const timer = setTimeout(() => {
      if (epoch !== playbackEpoch.current || document.visibilityState === "hidden" || (!automaticRef.current && !stepRef.current)) return;
      void mutate(groupRequests.current ? "AI正在完成整项行动…" : "AI计算中", "/advance", { submitter: "SYSTEM" });
    }, delay);
    return () => clearTimeout(timer);
  }, [game, working, pending, error, pauseWanted, sourceView, mutate, pageVisible, automatic, stepRequested, cooldownUntil, presentation, pausePlayback]);

  const checkPending = async () => {
    const saved = pendingRef.current;
    if (!saved || operation.current) return;
    if (!saved.game_id) { setNotice("新建请求尚无会话编号，请重试同一请求恢复新局。"); return; }
    operation.current = true; setWorking("核验请求"); setError(null);
    const token = generation.current;
    try {
      const value = await battleApi<{ status: string; snapshot?: Snapshot; receipt?: MutationReceipt }>(BASE + "/" + encodeURIComponent(saved.game_id) + "/requests/" + encodeURIComponent(String(saved.body.request_id)));
      if (value.status === "COMMITTED" && value.snapshot && value.receipt?.committed && value.receipt.request_id === saved.body.request_id) {
        clearAcknowledged(String(saved.body.request_id)); pendingRef.current = readPending(); if (mounted.current && token === generation.current) setPending(pendingRef.current);
        pausePlayback();
        if (accept(value.snapshot, token)) processCommittedReceipt(value.snapshot, value.receipt, false);
        if (mounted.current && token === generation.current) setNotice("请求已保存，已恢复到服务确认的对局；播放保持暂停。");
      } else if (value.status === "COMMITTED") {
        if (mounted.current && token === generation.current) setNotice("服务缺少匹配的持久回执，待确认请求仍保留。");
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
    if (!requestedId.trim() || working || operation.current) return;
    if (pendingRef.current && requestedId.trim() !== pendingRef.current.game_id) {
      setError("请先核验当前待确认请求，再切换对局。"); return;
    }
    pausePlayback(); groupRequests.current = 0; setGroupActive(false);
    const token = ++generation.current;
    setError(null); setNotice(""); setWorking("恢复对局"); setReadingEvents(false); setEventArchive(null);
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
    pausePlayback();
    pauseRef.current = true; setPauseWanted(true); if (!pendingRef.current) setError(null);
    setNotice(pendingRef.current ? "已停止本页后续AI派发；当前请求仍待确认，请核验或重试。确认后再保存暂停，服务尚未确认暂停。" : "正在请求暂停，服务确认前尚未暂停。");
  };
  const resume = async () => {
    pauseRef.current = false; setPauseWanted(false);
    await mutate("继续对局", "/resume", { submitter: "REFEREE" });
  };
  const refreshCurrent = async () => {
    if (!game || working) return;
    pausePlayback(); groupRequests.current = 0; setGroupActive(false);
    const token = generation.current; setWorking("刷新对局"); setError(null);
    try { await refresh(game.game_id, token); }
    catch (caught) { if (mounted.current && token === generation.current) setError(caught instanceof Error ? caught.message : "刷新失败"); }
    finally { if (mounted.current && token === generation.current) setWorking(""); }
  };
  const exitTable = async () => {
    const current = gameRef.current;
    if (!current) return;
    pausePlayback();
    if (operation.current || working || pauseWanted) {
      setNotice("已暂停本页播放。请等待当前操作保存后再退出。");
      return;
    }
    if (annotation.trim() || correctionDraft.current) {
      setNotice("请先保存批注或处理裁判草稿，再退出对局。");
      return;
    }

    operation.current = true;
    const token = ++generation.current;
    setWorking("核验对局保存");
    setNotice("");
    try {
      if (readPending()) throw new Error("请先核验或重试待确认请求，再退出。");
      const confirmed = await battleApi<Snapshot>(BASE + "/" + encodeURIComponent(current.game_id));
      if (!mounted.current || token !== generation.current) return;
      if (confirmed.game_id !== current.game_id || confirmed.branch_id !== current.branch_id || snapshotIsOlder(current, confirmed)) {
        throw new Error("服务返回的对局进度与当前记录不符，请刷新核验。");
      }
      if (readPending()) throw new Error("出现新的待确认请求，请核验后再退出。");
      localStorage.setItem(BATTLE_LAST, current.game_id);
      localStorage.setItem(BATTLE_EXITED, current.game_id);
      if (localStorage.getItem(BATTLE_LAST) !== current.game_id || localStorage.getItem(BATTLE_EXITED) !== current.game_id) {
        throw new Error("本机未能记住会话编号，请记录编号后重试。");
      }
      gameRef.current = null;
      setGame(null);
      setPresentation(null);
      setEventArchive(null);
      setReadingEvents(false);
      setExitedId(current.game_id);
      setSessionId(current.game_id);
      setSetupOpen(false);
      setAnnotationSeq("");
      setError(null);
      setNotice("已核验服务端存档 · 第 " + confirmed.view.round + " 轮 · 行动编号 " + confirmed.decision_seq);
    } catch (caught) {
      if (mounted.current && token === generation.current) {
        setNotice(caught instanceof Error ? caught.message : "无法核验保存，请重试。");
      }
    } finally {
      operation.current = false;
      if (mounted.current && token === generation.current) setWorking("");
    }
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
  const tradingAction = game?.last_trading_action ?? game?.last_completed_action;
  const latestTradeEffect = tradingAction?.display_effects.find(effect => effect.kind === "TRADING_HOUSE");
  const tradeHighlight = latestTradeEffect?.sold_good && !latestTradeEffect.cleared && view && JSON.stringify(view.trading_house) === JSON.stringify(latestTradeEffect.after) ? latestTradeEffect.before.length : undefined;
  const tradeToken = game?.game_id + ":" + tradingAction?.actor + ":" + tradingAction?.sequence;
  const tradeSummary = (tradingAction?.display_effects ?? game?.display_effects ?? []).filter(effect => effect.kind === "TRADING_HOUSE").map(effect => (tradingAction ? "最近交易 · 第" + tradingAction.round + "轮：" : "") + tradeEffectText(effect, tradingAction, game?.seat_names)).join(" ");
  const displayedEvents = eventArchive?.game_id === game?.game_id ? eventArchive?.events ?? [] : view?.events ?? [];
  const expectedHumans = mode === "H1_A3" ? 1 : 3;
  const selectedModel = models.find(item => item.model_id === modelId);
  const locked = Boolean(working || pending);
  const actor = game ? game.actor : null;
  const actorName = actor == null ? "无" : (game?.seat_names[actor] ?? "玩家") + " · 座位" + (actor + 1);
  const mayorAllocation = game && !sourceView && !game.bot_pending && game.allocation?.actor === actor
    ? game.allocation : null;
  const mayorIdentity = game && mayorAllocation ? mayorDraftIdentity(game, mayorAllocation) : null;
  const captainStorage = game && !sourceView && !game.bot_pending && game.storage?.actor === actor
    ? game.storage : null;
  const storageIdentity = game && captainStorage ? captainDraftIdentity(game, captainStorage) : null;
  const seatDecision = mayorIdentity ?? storageIdentity;
  const drawerScope = seatDecision ?? game?.game_id ?? "";
  const seatsExpanded = seatDrawer?.scope === drawerScope ? seatDrawer.expanded : Boolean(seatDecision && !game?.paused);
  const setSeatsExpanded = (expanded: boolean) => setSeatDrawer({ scope: drawerScope, expanded });
  const openSeatDecision = (id: string) => {
    setSeatsExpanded(true);
    requestAnimationFrame(() => {
      const board = document.getElementById(id);
      board?.focus({ preventScroll: true });
      board?.scrollIntoView?.({ block: "start" });
    });
  };
  const humanActions = game && !game.allocation && !game.storage ? game.actions : [];
  const boardActions = sourceView ? [] : humanActions.filter(action => action.target);
  const activeBoardArea = boardActions[0]?.target?.area;
  const panelActions = humanActions.filter(action => !action.target);
  const actionsDisabled = locked || sourceView || Boolean(game?.paused) || pauseWanted;
  const chooseAction = (action: NamedAction) => {
    if (!game || actor == null || actionsDisabled) return;
    void mutate("提交行动", "/actions", { actor, action_id: action.action_id, submitter: game.mode === "H3_A1" ? submitter : "HUMAN" });
  };
  const status = error ? (pending ? "保存或确认失败 · 已停止推进" : "读取失败 · 已停止推进") : working || (sourceView ? "来源对局 · 只读" : game?.paused ? "已暂停" : game?.view.game_over ? "对局结束" : game?.bot_pending ? automatic || stepRequested ? "等待AI计算" : "播放已暂停 · 等待AI行动" : game ? "等待真人行动" : exitedId ? "对局已保存" : "准备开局");

  const tabletop = Boolean(game && view?.initial_governor != null && !classic && !setupOpen && !sourceView && !error && !(pending && !working) && !game.paused);
  const editing = tabletop && storageIdentity && editorHidden !== storageIdentity;
  const submitAllocation = (placements: MayorPlacements) => game && mayorAllocation
    ? mutate("提交完整殖民者分配", "/colonist-allocation", {
      actor: mayorAllocation.actor, placements, submitter: game.mode === "H3_A1" ? submitter : "HUMAN",
    })
    : Promise.resolve(false);
  useEffect(() => {
    if (!editing) return;
    const panel = document.getElementById("battle-seats");
    if (panel) {
      panel.scrollTop = 0;
      panel.parentElement?.scrollTo?.(0, 0);
      panel.querySelector<HTMLElement>("#battle-captain-storage")?.focus({ preventScroll: true });
    }
  }, [editing, seatDecision]);

  return <main className="battle-shell" data-tabletop={tabletop} data-editing={Boolean(editing)}>
    {tabletop && game && <Tabletop key={game.game_id} game={game} editing={Boolean(editing)} disabled={actionsDisabled}
      status={notice || status} actions={humanActions} choose={chooseAction}
      editor={captainStorage ? "保留货物" : ""}
      allocation={mayorAllocation} onAllocation={submitAllocation}
      edit={() => { setSeatsExpanded(true); setEditorHidden(""); }}
      playback={automatic || stepRequested} togglePlayback={automatic || stepRequested ? pausePlayback : startPlayback}
      step={requestOneAction} speed={playbackSpeed} changeSpeed={changeSpeed}
      submitter={submitter} setSubmitter={setSubmitter}
      exit={() => void exitTable()} classic={() => { setClassic(true); window.scrollTo(0,0); }}
      presentation={presentation?.lines.slice(0, presentation.revealed) ?? []} />}
    {editing && <button className="table-hide" onClick={() => setEditorHidden(storageIdentity)}>暂收草稿 · 查看桌面</button>}
    <header className="battle-header"><div><p className="battle-kicker">PUERTO RICO · 本地四人桌</p><h1>波多黎各</h1></div>
      <nav aria-label="对局操作">
        {game && view?.initial_governor != null && !sourceView && !game.paused &&
          <button onClick={() => { setClassic(false); setSetupOpen(false); }}>桌游视图</button>}
        <button disabled={Boolean(working)} onClick={() => setSetupOpen(!setupOpen)}>{setupOpen ? "收起开局设置" : "新建 / 继续"}</button>
        {game && <button disabled={working === "核验对局保存"} onClick={() => void exitTable()}>保存并退出</button>}
        {!PORTABLE && <><a href="http://127.0.0.1:8765/battle">旧版对局</a>
          <a href="/">随机 Bot 桌</a></>}
      </nav>
      <span className={"battle-status " + (error ? "has-error" : game?.paused ? "is-paused" : "")} role="status">{status}</span>
    </header>
    {setupOpen && <section className="battle-setup">
      <div className="battle-setup-heading"><h2>开局设置</h2><small>默认玩家编号按初始行动顺序确定，座位用于分配真人和 AI。可自定义姓名。</small><span>同一电脑 · 各自计分 · 无需账户</span></div>
      <div className="battle-form-row"><label>对局模式<select aria-label="对局模式" value={mode} onChange={event => { const next = event.target.value as typeof mode; setMode(next); setHumanSeats(next === "H1_A3" ? [0] : [0, 1, 2]); }}><option value="H1_A3">1真人 ＋ 3AI</option><option value="H3_A1">3真人 ＋ 1AI</option></select></label>
        <label>AI模型<select aria-label="AI模型" value={modelId} onChange={event => setModelId(event.target.value)}>{models.length ? models.map(model => <option key={model.model_id} value={model.model_id} disabled={model.available === false}>{model.label ?? model.name ?? model.model_id}{model.available === false ? " · 不可用" : ""}</option>) : <option value={DEFAULT_MODEL}>Evolver 1.52 · 等待模型目录</option>}</select></label>
        <p>新局固定所选 AI 版本，继续旧局时沿用该局的 AI。</p></div>
      <div className="battle-seat-setup">{names.map((name, seat) => <div key={seat}><span className={"seat-badge seat-" + seat}>座位{seat + 1}</span><input aria-label={"座位" + (seat + 1) + "姓名"} maxLength={40} value={name} onChange={event => setNames(names.map((value, index) => index === seat ? event.target.value : value))} /><select aria-label={"座位" + (seat + 1) + "类型"} value={humanSeats.includes(seat) ? "HUMAN" : "MODEL"} onChange={event => setHumanSeats(event.target.value === "HUMAN" ? [...humanSeats, seat].sort() : humanSeats.filter(value => value !== seat))}><option value="HUMAN">真人</option><option value="MODEL">AI</option></select></div>)}</div>
      {humanSeats.length !== expectedHumans && <p className="battle-warning">本模式需要{expectedHumans}个真人座位，目前为{humanSeats.length}个。</p>}
      {selectedModel?.available === false && <p className="battle-warning">{selectedModel.reason ?? "该模型当前不可用，请核验后再开局。"}</p>}
      <div className="battle-form-row"><button className="battle-primary" disabled={locked || !selectedModel || selectedModel.available === false || humanSeats.length !== expectedHumans || names.some(value => !value.trim())} onClick={() => void mutate("新建对局", "", { mode, human_seats: humanSeats, seat_names: names.map(value => value.trim()), model_id: modelId })}>创建新对局</button>
        <label>继续会话<input aria-label="继续会话编号" value={sessionId} onChange={event => setSessionId(event.target.value)} placeholder="粘贴会话编号" /></label><button disabled={Boolean(working) || !sessionId} onClick={() => void openSession()}>恢复 / 刷新</button></div>
    </section>}
    {error && <div className="battle-alert" role="alert">{error}</div>}
    {notice && <p className="battle-notice" role="status">{notice}</p>}
    {pending && <section className="battle-pending"><strong>待确认：{pending.kind}</strong><span>请求已保存在本机，确认前停止新操作。</span><code>{String(pending.body.request_id).slice(0, 16)}</code><button disabled={Boolean(working)} onClick={() => void transmit(pending)}>重试同一请求</button><button disabled={Boolean(working)} onClick={() => void checkPending()}>核验保存状态</button></section>}
    {!game || !view ? <section className="battle-empty">
      <h2>{exitedId ? "对局已保存，可以稍后继续" : "准备好开一局"}</h2>
      {exitedId ? <><p>继续后仍需手动启动 AI 播放。</p><button className="battle-primary" disabled={locked} onClick={() => void openSession(exitedId)}>继续已保存对局</button></>
        : <p>选择座位和模型开始。棋盘与筹码 VP 公开，未来农田保持隐藏。</p>}
    </section> : <>
      <div className="battle-round-bar">
        <div><strong>第 {view.round} 轮</strong><span>{game.mode === "H1_A3" ? "1 真人 · 3 AI" : "3 真人 · 1 AI"}</span></div>
        <nav aria-label="棋盘分区"><a href="#battle-current">当前行动</a><a href="#battle-shared">公共区</a><a href="#battle-log">对局记录</a></nav>
        {typeof game.parent?.game_id === "string" && <button disabled={locked} onClick={() => void openSource(String(game.parent!.game_id))}>查看来源对局</button>}
      </div>
      {sourceView && navigation && <section className="battle-pending"><strong>来源对局只读查看</strong><span>不会在此派发AI或改动原局。历史编号属于当前来源分支。</span><button disabled={locked} onClick={() => void openSession(navigation.child_id)}>返回修正分支</button><code>{navigation.child_id}</code></section>}
      <div className="battle-workspace">
        <div className="battle-main">
          <section id="battle-current" className="battle-action-bar" aria-label="当前行动">
            <div className="battle-action-heading"><div><span className="battle-kicker">{roles[view.current_role ?? ""] ?? "选择角色"}</span><h2>{view.game_over ? "对局结束" : "行动：" + actorName}</h2></div>
              <div className="battle-actions-meta">{game.mode === "H3_A1" && !game.bot_pending && !game.paused && <label>录入来源<select aria-label="录入来源" value={submitter} onChange={event => setSubmitter(event.target.value as typeof submitter)}><option value="REFEREE">裁判代录</option><option value="HUMAN">本人录入</option></select></label>}{(!view.game_over || game.mode === "H3_A1") && <button disabled={sourceView || working === "核验对局保存" || (game.paused ? locked : pauseWanted)} onClick={() => game.paused ? void resume() : requestPause()}>{game.paused ? "手动继续对局" : pauseWanted ? "等待暂停确认" : "暂停 / 裁判修正"}</button>}</div></div>
            {game.paused ? <p className="battle-warning">对局已暂停。可核验棋盘和历史；修正分支创建后仍需手动继续。</p> : game.bot_pending ? <p>AI按本局冻结模型计算，完成后自动保存。可请求暂停。</p> : <p>本次提交归属 <strong>{actorName}</strong> · {game.mode === "H3_A1" ? sourceLabel(submitter) : "真人录入"}，共用电脑不核验实际点击者身份。</p>}
            {!game.allocation && !game.storage && game.micro && <div className="battle-micro"><strong>{game.micro.kind === "mayor" ? "殖民者分配" : "仓储选择"}</strong>{game.micro.kind === "mayor" ? <><span>总计{game.micro.total}人 · 剩余{game.micro.remaining}人</span><div>{game.micro.targets?.map((target, index) => <span className={index === game.micro!.index ? "is-current" : ""} key={index}>{target.label} {game.micro!.values[index] ?? 0}/{target.label === "圣胡安" ? "不限" : target.capacity}</span>)}</div></> : <div>{game.micro.goods?.map((good, index) => <span className={index === game.micro!.index ? "is-current" : ""} key={good}>{goods[good] ?? good}：保留{game.micro!.values[index] ?? 0}/{game.micro!.current?.[index]}</span>)}</div>}<small>按目标选择数量；最后确认完整方案。</small></div>}
            {mayorAllocation && <button className="battle-action-link" onClick={() => openSeatDecision("battle-mayor-board")}>前往玩家棋盘分配</button>}
            {captainStorage && <button className="battle-action-link" onClick={() => openSeatDecision("battle-captain-storage")}>前往玩家棋盘保留货物</button>}
            {panelActions.length > 0 && <div className="battle-legal-actions">{panelActions.map(action =>
              <button className="battle-primary" key={action.action_id} disabled={actionsDisabled} onClick={() => chooseAction(action)}>{action.label}</button>)}</div>}
          </section>
          {activeBoardArea && <div className="battle-action-dock"><a className="battle-action-link" href={"#" + boardAreaId(activeBoardArea)}
            onClick={event => { event.preventDefault(); const target = document.getElementById(boardAreaId(activeBoardArea)); target?.focus({ preventScroll: true }); target?.scrollIntoView?.({ block: "start" }); }}>
            前往{boardAreaNames[activeBoardArea]}操作</a></div>}
          <section className="battle-playback" aria-label="AI播放控制">
            <div><h2>{automatic ? "自动播放" : stepRequested ? "正在完成一个动作" : "播放已暂停"}</h2><p>{groupActive ? "当前AI动作的微步骤已保存，继续将完成同一动作。" : "每一步为一个完整行动，播放暂停时仍可手动落子。"}</p></div>
            <label>动作间隔<select aria-label="AI动作间隔" value={playbackSpeed} onChange={event => changeSpeed(Number(event.target.value))}>{PLAYBACK_SPEEDS.map(seconds => <option key={seconds} value={seconds}>{seconds}秒</option>)}</select></label>
            <button aria-pressed={automatic || stepRequested} disabled={!automatic && !stepRequested && (sourceView || game.paused || view.game_over || Boolean(error) || Boolean(working) || Boolean(pending) || !pageVisible)} onClick={() => automatic || stepRequested ? pausePlayback() : startPlayback()}>{automatic || stepRequested ? "暂停播放" : "自动播放"}</button>
            <button disabled={locked || sourceView || game.paused || view.game_over || !game.bot_pending || Boolean(error) || !pageVisible} onClick={requestOneAction}>下一个完整动作</button>
            <details className="battle-playback-help"><summary>播放与暂停说明</summary><p>播放暂停只停止本页派发。在途操作仍会核验保存，裁判暂停则会写入服务端。</p></details>
          </section>
          {presentation && <section className="battle-presentation" aria-label="本次完整行动"><strong>{game.seat_names[presentation.action.actor]} · {presentation.action.label}</strong><ol aria-live="polite">{presentation.lines.slice(0, presentation.revealed).map((line, index) => <li key={index}>{line}</li>)}</ol></section>}
          {view.game_over && <section className="battle-results"><h2>最终得分</h2>{view.ranking_groups?.map((group, index) => <p key={index}>第{1 + (view.ranking_groups?.slice(0, index).reduce((sum, item) => sum + item.length, 0) ?? 0)}名{group.length > 1 ? "（并列）" : ""}：{group.map(seat => (game.seat_names[seat] ?? "座位" + (seat + 1)) + " " + view.final_scores?.[String(seat)] + "分").join("、")}</p>)}
              {game.match_report === "saved" && <div className="battle-report-saved" role="status">
                <strong>中文战报和 JSON 对局记录已保存</strong>
                <p>在解压目录的 <code>runs/local_battle_ux/战报/</code> 中查找 <code>{game.game_id}</code>。分享前请检查姓名和批注。</p>
              </div>}
              {game.match_report === "failed" && <p className="battle-warning" role="alert">对局已保存，自动战报未能完整生成。请检查磁盘空间和写入权限，再点「刷新当前局」重试，也可手动导出对局记录。</p>}
            </section>}
          {game.paused && game.mode === "H3_A1" && !sourceView && <CorrectionPanel key={game.game_id + ":" + game.revision} game={game} locked={locked} onDraftChange={trackCorrectionDraft} onFork={async extra => { await mutate("创建修正分支", "/fork", extra); }} />}
          <BattleSharedBoard view={view} actions={boardActions} activeArea={activeBoardArea} disabled={actionsDisabled} onChoose={chooseAction}
            governor={"总督 · " + game.seat_names[view.governor] + "（座位 " + (view.governor + 1) + "）"}
            tradeSummary={tradeSummary} tradeHighlight={tradeHighlight} tradeToken={tradeToken} />
          <div id="battle-log" className="battle-bottom"><section><h2>公开事件</h2><button disabled={readingEvents} onClick={() => void readMoreEvents()}>{readingEvents ? "读取历史中…" : eventArchive?.game_id === game.game_id ? eventArchive.has_more ? "继续读取历史事件" : "读取新增事件" : "从头读取完整事件"}</button><small> {eventArchive?.game_id === game.game_id ? "历史已读" : "最近"} {displayedEvents.length}条</small><ol className="battle-event-list">{displayedEvents.slice().reverse().map((event, index) => <li key={index}>{publicEventText(event, game.seat_names, view)}</li>)}</ol></section>
            <section><h2>决策批注</h2><select aria-label="批注对应动作" value={annotationSeq} onChange={event => setAnnotationSeq(event.target.value)}><option value="">选择已保存的真人动作</option>{game.human_decisions.map(item => <option key={item.sequence} value={item.sequence}>#{item.sequence} · {item.actor == null ? "" : game.seat_names[item.actor] + " · "}{item.label}</option>)}</select><textarea aria-label="决策批注" maxLength={4000} placeholder="记录思路，批注不改变棋盘或自动作为训练数据。" value={annotation} onChange={event => setAnnotation(event.target.value)} /><button disabled={locked || sourceView || !annotation.trim() || annotationSeq === ""} onClick={() => void mutate("保存批注", "/annotations", { target_seq: Number(annotationSeq), text: annotation.trim(), submitter: game.mode === "H3_A1" ? submitter : "HUMAN" }).then(() => { if (!pendingRef.current) setAnnotation(""); })}>保存批注</button><div>{game.annotations.map((item, index) => <p key={index}>#{item.target_seq ?? item.sequence} {item.text}</p>)}</div></section></div>
          <footer className="battle-footer">
            <details className="battle-session-details"><summary>会话与保存信息</summary><div className="battle-session-line"><span>会话 {game.game_id}</span><span>分支 {game.branch_id} · 已保存 #{game.decision_seq}</span><span>{game.model.model_id} · {game.model.checkpoint_sha256.slice(0, 12)}</span><span>筹码 VP 公开 · 记录仅保存在本机</span>{game.parent && <span>修正分支 · 原历史保留</span>}</div></details>
            <button disabled={Boolean(working)} onClick={() => void download()}>导出对局记录</button><a href={BASE + "/" + encodeURIComponent(game.game_id) + "/replay.jsonl"} download>下载 JSONL</a><button disabled={Boolean(working)} onClick={() => void refreshCurrent()}>刷新当前局</button>
          </footer>
        </div>
        <BattleSeatPanel key={game.game_id} game={game} sourceView={sourceView} expanded={Boolean(editing) || seatsExpanded} setExpanded={expanded => { if (editing && !expanded) setEditorHidden(storageIdentity); setSeatsExpanded(expanded); }}
          allocation={tabletop ? null : mayorAllocation} mayorIdentity={mayorIdentity} storage={captainStorage} storageIdentity={storageIdentity} locked={locked || pauseWanted}
          onAllocation={submitAllocation}
          onStorage={kept => captainStorage ? mutate("提交船长保留方案", "/storage-plan", {
            actor: captainStorage.actor, kept, submitter: game.mode === "H3_A1" ? submitter : "HUMAN",
          }) : Promise.resolve(false)} />
      </div>
    </>}
    <span className="battle-storage-note" data-pending-storage={BATTLE_PENDING} />
  </main>;
}
