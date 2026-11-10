import { useEffect, useRef, useState } from "react";
import { battleApi } from "./battleClient";
import { type BattleGame, goods } from "./battleTypes";

type Board = {
  players: { seat: number; doubloons: number; vp_chips: number; vp_overflow: number; goods: Record<string, number>;
    plantations: { kind: string; colonists: number }[]; quarries: { colonists: number }[];
    buildings: { kind: string; colonists: number }[]; san_juan_colonists: number }[];
  face_up_plantations: string[]; quarry_supply: number; colonist_supply: number; colonist_ship: number;
  vp_supply: number; goods_supply: Record<string, number>; building_supply: Record<string, number>;
  trading_house: string[]; cargo_ships: { ship_id: number; capacity: number; good: string | null; load: number }[];
};
type Checkpoint = { sequence: number; decision_kind: string; editable: boolean; label: string; actor?: number };
type BoardResponse = { checkpoint_seq: number; requested_checkpoint_seq: number; board: Board; editable: boolean; rewound_micro_group: boolean };
type Preview = { checkpoint_seq: number; requested_checkpoint_seq: number; rewound_micro_group: boolean; editable: boolean; changes: { path: string; before: unknown; after: unknown }[]; next_actor: number | null; board_after: Board; board_before: Board };
function NumberField({ label, value, onChange, max }: { label: string; value: number; onChange: (value: number) => void; max?: number }) {
  return <label className="battle-number-field"><span>{label}</span><input aria-label={label} type="number" min={0} step={1} max={max} value={value} onChange={event => { const number = Number(event.target.value); if (Number.isInteger(number) && number >= 0) onChange(number); }} /></label>;
}
function ValueText({ value }: { value: unknown }) {
  if (value === null) return <>空</>;
  if (typeof value !== "object") return <>{String(value)}</>;
  if (Array.isArray(value)) return <>{value.length ? value.map(item => typeof item === "object" ? Object.values(item ?? {}).join(" / ") : String(item)).join("、") : "空"}</>;
  return <>{Object.entries(value).map(([key, item]) => key + "：" + String(item)).join("，")}</>;
}
export default function CorrectionPanel({ game, locked, onFork, onDraftChange }: {
  game: BattleGame;
  locked: boolean;
  onFork: (extra: Record<string, unknown>) => Promise<void>;
  onDraftChange?: (dirty: boolean) => void;
}) {
  const [checkpoints, setCheckpoints] = useState<Checkpoint[]>([]);
  const [selection, setSelection] = useState({ context: "", value: "" });
  const [loaded, setLoaded] = useState<BoardResponse | null>(null);
  const [draft, setDraft] = useState<Board | null>(null);
  const [editing, setEditing] = useState(false);
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const historyGeneration = useRef(0);
  const boardGeneration = useRef(0);
  const path = "/api/v2/human-games/" + encodeURIComponent(game.game_id);
  const context = path + ":" + game.revision;
  const checkpoint = selection.context === context ? selection.value : "";
  const buildingName = (kind: string) => game.view.building_supply.find(item => item.kind === kind)?.name ?? kind;
  const hasDraft = editing || Boolean(reason.trim());

  useEffect(() => {
    onDraftChange?.(hasDraft);
    return () => onDraftChange?.(false);
  }, [hasDraft, onDraftChange]);

  useEffect(() => {
    const token = ++historyGeneration.current;
    setLoaded(null); setDraft(null); setPreview(null); setError(""); setSelection({ context, value: "" }); setCheckpoints([]);
    void battleApi<{ checkpoints: Checkpoint[] }>(path + "/history").then(value => {
      if (token !== historyGeneration.current) return;
      setCheckpoints(value.checkpoints);
      if (value.checkpoints.length) setSelection({ context, value: String(value.checkpoints[value.checkpoints.length - 1].sequence) });
    }).catch(caught => { if (token === historyGeneration.current) setError(caught.message); });
    return () => { ++historyGeneration.current; };
  }, [path, context]);

  useEffect(() => {
    if (checkpoint === "") { setBusy(false); return; }
    const token = ++boardGeneration.current; setBusy(true); setPreview(null); setError(""); setEditing(false); setDraft(null); setLoaded(null);
    void battleApi<BoardResponse>(path + "/correction-board?checkpoint_seq=" + checkpoint).then(value => {
      if (token !== boardGeneration.current) return;
      setLoaded(value); setDraft(structuredClone(value.board));
    }).catch(caught => { if (token === boardGeneration.current) setError(caught.message); })
      .finally(() => { if (token === boardGeneration.current) setBusy(false); });
    return () => { ++boardGeneration.current; };
  }, [checkpoint, path, context]);

  const edit = (change: (board: Board) => void) => {
    if (!draft) return;
    const next = structuredClone(draft); change(next); setDraft(next); setPreview(null);
  };
  const previewChanges = async () => {
    if (!loaded || !draft || busy) return;
    const token = boardGeneration.current; setBusy(true); setError(""); setPreview(null);
    try {
      const value = await battleApi<Preview>(path + "/corrections/preview", {
        request_id: crypto.randomUUID(), branch_id: game.branch_id, revision: game.revision,
        decision_seq: game.decision_seq, checkpoint_seq: Number(checkpoint),
        patch: editing ? draft : {}, reason: reason.trim(), submitter: "REFEREE",
      });
      if (token === boardGeneration.current) setPreview(value);
    } catch (caught) { if (token === boardGeneration.current) setError(caught instanceof Error ? caught.message : "预览失败"); }
    finally { if (token === boardGeneration.current) setBusy(false); }
  };
  return <section className="battle-correction">
    <div className="battle-setup-heading"><h2>裁判修正 · 创建新分支</h2><span>原对局和历史始终保留</span></div>
    <p>先选择完整历史点。公开资源编辑只在角色选择边界开放；其余历史点可纯回退。请同时平衡公共池，预览会核验资源与局面完整性。</p>
    {error && <p className="battle-alert" role="alert">{error}</p>}
    <div className="battle-form-row"><label>历史检查点<select aria-label="修正历史点" value={checkpoint} disabled={busy || locked} onChange={event => setSelection({ context, value: event.target.value })}><option value="">选择历史点</option>{checkpoints.map(item => <option key={item.sequence} value={item.sequence}>#{item.sequence} · {item.label} · {item.editable ? "可修公开棋盘" : "仅回退"}</option>)}</select></label>
      <label className="battle-checkbox"><input type="checkbox" checked={editing} disabled={!loaded?.editable || busy || locked} onChange={event => { setEditing(event.target.checked); setPreview(null); }} />编辑公开棋盘</label></div>
    {busy && <p role="status">正在核验历史局面…</p>}
    {loaded?.rewound_micro_group && <p className="battle-warning">所选位置位于组合动作中途，已退回该组合开始前的完整状态 #{loaded.checkpoint_seq}。</p>}
    {loaded && !loaded.editable && <p className="battle-notice">此历史点支持保留棋盘原样回退；编辑资源请选择标记“可修公开棋盘”的角色选择边界。</p>}
    {draft && loaded && <fieldset className="battle-correction-board" disabled={!editing || busy || locked}>
      <legend>公开棋盘{editing ? " · 编辑中" : " · 只读预览"}</legend>
      <details open><summary>公共资源与供应</summary><div className="battle-field-grid">{(["quarry_supply", "colonist_supply", "colonist_ship", "vp_supply"] as const).map(key => <NumberField key={key} label={{ quarry_supply: "公共采石场", colonist_supply: "公共殖民者", colonist_ship: "殖民船", vp_supply: "公共VP筹码" }[key]} value={draft[key]} onChange={value => edit(board => { board[key] = value; })} />)}</div>
        <h3>商品公共池</h3><div className="battle-field-grid">{Object.entries(draft.goods_supply).map(([good, count]) => <NumberField key={good} label={(goods[good] ?? good) + "供应"} value={count} onChange={value => edit(board => { board.goods_supply[good] = value; })} />)}</div>
        <h3>建筑供应</h3><div className="battle-field-grid">{Object.entries(draft.building_supply).map(([kind, count]) => <NumberField key={kind} label={buildingName(kind) + "供应"} value={count} onChange={value => edit(board => { board.building_supply[kind] = value; })} />)}</div>
      </details>
      <details><summary>农田市场、交易所与货船</summary><h3>已翻开农田</h3><div className="battle-edit-rows">{draft.face_up_plantations.map((good, index) => <div key={index}><label>市场农田{index + 1}<select aria-label={"市场农田" + (index + 1)} value={good} onChange={event => edit(board => { board.face_up_plantations[index] = event.target.value; })}>{Object.entries(goods).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label><button onClick={() => edit(board => { board.face_up_plantations.splice(index, 1); })}>移除</button></div>)}</div><button disabled={draft.face_up_plantations.length >= 5} onClick={() => edit(board => { board.face_up_plantations.push("corn"); })}>添加已翻开农田</button>
        <h3>交易所</h3><div className="battle-edit-rows">{draft.trading_house.map((good, index) => <div key={index}><select aria-label={"交易所商品" + (index + 1)} value={good} onChange={event => edit(board => { board.trading_house[index] = event.target.value; })}>{Object.entries(goods).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select><button onClick={() => edit(board => { board.trading_house.splice(index, 1); })}>移除</button></div>)}</div><button disabled={draft.trading_house.length >= 4} onClick={() => edit(board => { board.trading_house.push("corn"); })}>添加交易商品</button>
        <div className="battle-edit-rows">{draft.cargo_ships.map((ship, index) => <div key={ship.ship_id}><b>{ship.capacity}格货船</b><select aria-label={ship.capacity + "格货船商品"} value={ship.good ?? ""} onChange={event => edit(board => { board.cargo_ships[index].good = event.target.value || null; })}><option value="">空船</option>{Object.entries(goods).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select><NumberField label={ship.capacity + "格货船载量"} max={ship.capacity} value={ship.load} onChange={value => edit(board => { board.cargo_ships[index].load = value; })} /></div>)}</div>
      </details>
      {draft.players.map((player, index) => <details key={player.seat}><summary>座位{player.seat + 1} · {game.seat_names[player.seat]} · 筹码VP {player.vp_chips + player.vp_overflow}</summary>
        <div className="battle-field-grid"><NumberField label={"座位" + (player.seat + 1) + "金钱"} value={player.doubloons} onChange={value => edit(board => { board.players[index].doubloons = value; })} /><NumberField label={"座位" + (player.seat + 1) + "VP筹码"} value={player.vp_chips} onChange={value => edit(board => { board.players[index].vp_chips = value; })} /><NumberField label={"座位" + (player.seat + 1) + "溢出VP"} value={player.vp_overflow} onChange={value => edit(board => { board.players[index].vp_overflow = value; })} /><NumberField label={"座位" + (player.seat + 1) + "圣胡安"} value={player.san_juan_colonists} onChange={value => edit(board => { board.players[index].san_juan_colonists = value; })} />
          {Object.entries(player.goods).map(([good, count]) => <NumberField key={good} label={"座位" + (player.seat + 1) + (goods[good] ?? good)} value={count} onChange={value => edit(board => { board.players[index].goods[good] = value; })} />)}</div>
        <h3>岛屿</h3><div className="battle-edit-rows">{player.plantations.map((tile, tileIndex) => <div key={"p" + tileIndex}><label>农田{tileIndex + 1}<select aria-label={"座位" + (player.seat + 1) + "农田" + (tileIndex + 1)} value={tile.kind} onChange={event => edit(board => { board.players[index].plantations[tileIndex].kind = event.target.value; })}>{Object.entries(goods).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label><NumberField label={"座位" + (player.seat + 1) + "农田" + (tileIndex + 1) + "殖民者"} value={tile.colonists} max={1} onChange={value => edit(board => { board.players[index].plantations[tileIndex].colonists = value; })} /><button onClick={() => edit(board => { board.players[index].plantations.splice(tileIndex, 1); })}>移除农田</button></div>)}
          {player.quarries.map((tile, tileIndex) => <div key={"q" + tileIndex}><NumberField label={"座位" + (player.seat + 1) + "采石场" + (tileIndex + 1) + "殖民者"} max={1} value={tile.colonists} onChange={value => edit(board => { board.players[index].quarries[tileIndex].colonists = value; })} /><button onClick={() => edit(board => { board.players[index].quarries.splice(tileIndex, 1); })}>移除采石场</button></div>)}</div>
        <button disabled={player.plantations.length + player.quarries.length >= 12} onClick={() => edit(board => { board.players[index].plantations.push({ kind: "corn", colonists: 0 }); })}>添加农田</button><button disabled={player.plantations.length + player.quarries.length >= 12} onClick={() => edit(board => { board.players[index].quarries.push({ colonists: 0 }); })}>添加采石场</button>
        <h3>城市</h3><div className="battle-edit-rows">{player.buildings.map((building, buildingIndex) => <div key={buildingIndex}><select aria-label={"座位" + (player.seat + 1) + "建筑" + (buildingIndex + 1)} value={building.kind} onChange={event => edit(board => { board.players[index].buildings[buildingIndex].kind = event.target.value; })}>{game.view.building_supply.map(item => <option key={item.kind} value={item.kind}>{item.name}</option>)}</select><NumberField label={"座位" + (player.seat + 1) + buildingName(building.kind) + "殖民者"} value={building.colonists} max={game.view.building_supply.find(item => item.kind === building.kind)?.capacity} onChange={value => edit(board => { board.players[index].buildings[buildingIndex].colonists = value; })} /><button onClick={() => edit(board => { board.players[index].buildings.splice(buildingIndex, 1); })}>移除建筑</button></div>)}</div>
        <button disabled={player.buildings.length >= 12} onClick={() => { const next = game.view.building_supply.find(item => !player.buildings.some(building => building.kind === item.kind)); if (next) edit(board => { board.players[index].buildings.push({ kind: next.kind, colonists: 0 }); }); }}>添加建筑</button>
      </details>)}
    </fieldset>}
    <label className="battle-reason">修正 / 回退理由<textarea aria-label="修正理由" disabled={busy || locked} maxLength={2000} value={reason} placeholder="写明记录错误、实际局面及修正依据" onChange={event => { setReason(event.target.value); setPreview(null); }} /></label>
    <div className="battle-form-row"><button disabled={locked || busy || !loaded || !reason.trim()} onClick={() => void previewChanges()}>预览并核验修正</button><button disabled={locked || busy || !loaded} onClick={() => { if (loaded) setDraft(structuredClone(loaded.board)); setEditing(false); setPreview(null); setReason(""); setError(""); }}>取消草稿，保留暂停</button></div>
    {preview && <section className="battle-correction-preview"><h3>修正预览 · 尚未改动原局</h3><p>起点 #{preview.checkpoint_seq} · 下一行动者：{preview.next_actor == null ? "无" : game.seat_names[preview.next_actor] + "（座位" + (preview.next_actor + 1) + "）"} · {preview.changes.length}处修改</p>
      {preview.changes.length ? <table><thead><tr><th>字段</th><th>修正前</th><th>修正后</th></tr></thead><tbody>{preview.changes.map((item, index) => <tr key={index}><td>{item.path}</td><td><ValueText value={item.before} /></td><td><ValueText value={item.after} /></td></tr>)}</tbody></table> : <p>纯回退，所选历史点的棋盘保持原样。</p>}
      <p>理由：{reason}</p><button className="battle-primary" disabled={locked || busy} onClick={() => void onFork({ checkpoint_seq: Number(checkpoint), patch: editing ? draft : {}, reason: reason.trim(), submitter: "REFEREE" })}>确认创建新分支，保持暂停</button></section>}
  </section>;
}
