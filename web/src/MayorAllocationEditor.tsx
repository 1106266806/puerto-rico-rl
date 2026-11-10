import { useState } from "react";
import type { BattleGame, ColonistAllocation } from "./battleTypes";
import { BuildingIcon, CropIcon, QuarryIcon, WorkerIcon } from "./BattleIcons";

export const MAYOR_DRAFT_PREFIX = "puerto-rico-battle-ux-mayor-draft-v3:";
type Placements = { target_id: string; amount: number }[];
type DraftRecord = { version: 1; identity: string; decision_key: string; source: "CURRENT_BOARD_DRAFT"; values: Record<string, number> };
export function mayorDraftIdentity(game: Pick<BattleGame, "game_id" | "branch_id" | "decision_seq">, allocation: ColonistAllocation): string {
  return JSON.stringify({ allocation_key: allocation.allocation_key, game: game.game_id, branch: game.branch_id, sequence: game.decision_seq, actor: allocation.actor, total: allocation.total,
    targets: allocation.targets.map(target => [target.target_id, target.capacity, target.initial, target.current]) });
}
function initialValues(allocation: ColonistAllocation): Record<string, number> {
  const capacity = allocation.targets.filter(target => target.target_id !== "san_juan").reduce((sum, target) => sum + target.capacity, 0);
  return Object.fromEntries(allocation.targets.map(target => [target.target_id, target.target_id === "san_juan" ? Math.max(0, allocation.total - capacity) : target.initial]));
}
function readDraft(identity: string, allocation: ColonistAllocation) {
  const baseline = initialValues(allocation);
  try {
    const raw = localStorage.getItem(MAYOR_DRAFT_PREFIX + identity);
    if (!raw) return { values: baseline, restored: false, error: "" };
    const value = JSON.parse(raw) as DraftRecord;
    const keys = allocation.targets.map(target => target.target_id);
    if (value.version !== 1 || value.identity !== identity || value.source !== "CURRENT_BOARD_DRAFT" || !value.values
      || Object.keys(value.values).length !== keys.length
      || allocation.targets.some(target => !Number.isInteger(value.values[target.target_id]) || value.values[target.target_id] < 0 || value.values[target.target_id] > target.capacity)
      || value.values.san_juan !== baseline.san_juan
      || allocation.targets.filter(target => target.target_id !== "san_juan").reduce((sum, target) => sum + value.values[target.target_id], 0) > allocation.total - baseline.san_juan) {
      throw new Error("本机草稿身份或人数不符，未套用；可用当前棋盘重新草拟。");
    }
    return { values: value.values, restored: true, error: "" };
  } catch (caught) { return { values: baseline, restored: false, error: caught instanceof Error ? caught.message : "本机草稿读取失败。" }; }
}
export default function MayorAllocationEditor({ game, allocation, locked, readOnly, onSubmit }: {
  game: BattleGame; allocation: ColonistAllocation; locked: boolean; readOnly: boolean;
  onSubmit: (placements: Placements) => Promise<boolean>;
}) {
  const identity = mayorDraftIdentity(game, allocation);
  const [draft, setDraft] = useState(() => readDraft(identity, allocation));
  const [saving, setSaving] = useState(false);
  const baseline = initialValues(allocation);
  const stations = allocation.targets.filter(target => target.target_id !== "san_juan");
  const player = game.view?.players.find(seat => seat.seat === allocation.actor);
  const working = stations.reduce((sum, target) => sum + draft.values[target.target_id], 0);
  const idle = baseline.san_juan ?? 0;
  const remaining = allocation.total - idle - working;
  const disabled = locked || readOnly || saving;
  const persist = (values: Record<string, number>) => {
    const record: DraftRecord = { version: 1, identity, decision_key: allocation.decision_key, source: "CURRENT_BOARD_DRAFT", values };
    const raw = JSON.stringify(record);
    localStorage.setItem(MAYOR_DRAFT_PREFIX + identity, raw);
    if (localStorage.getItem(MAYOR_DRAFT_PREFIX + identity) !== raw) throw new Error("草稿保存后读回失败，尚未发送分配。");
    return raw;
  };
  const edit = (targetId: string, value: number) => {
    const target = stations.find(item => item.target_id === targetId);
    if (disabled || !target || !Number.isInteger(value) || value < 0 || value > target.capacity || value - draft.values[targetId] > remaining) return;
    const values = { ...draft.values, [targetId]: value };
    try { persist(values); setDraft({ values, restored: false, error: "" }); }
    catch (caught) { setDraft({ values, restored: false, error: caught instanceof Error ? caught.message : "草稿保存失败，尚未提交。" }); }
  };
  const reset = () => {
    try { persist(baseline); setDraft({ values: baseline, restored: false, error: "" }); }
    catch (caught) { setDraft({ values: baseline, restored: false, error: caught instanceof Error ? caught.message : "草稿保存失败。" }); }
  };
  const submit = async () => {
    if (disabled || remaining !== 0 || !allocation.can_submit) return;
    setSaving(true);
    try {
      const raw = persist(draft.values);
      const placements = allocation.targets.map(target => ({ target_id: target.target_id, amount: draft.values[target.target_id] }));
      const committed = await onSubmit(placements);
      if (committed && localStorage.getItem(MAYOR_DRAFT_PREFIX + identity) === raw) localStorage.removeItem(MAYOR_DRAFT_PREFIX + identity);
    } catch (caught) { setDraft(current => ({ ...current, error: caught instanceof Error ? caught.message : "分配未确认，请保留草稿。" })); }
    finally { setSaving(false); }
  };
  return <section className="battle-mayor-editor" aria-label="市长整单分配">
    <div className="battle-mayor-heading"><div><h2>市长 · 一次分配全部殖民者</h2><p>沿用已上工布局，新领取与原待命人员进入可分配池。确认前只保存本机草稿。</p></div><button disabled={disabled} onClick={reset}>恢复棋盘布局</button></div>
    <div className="battle-mayor-totals"><span>总人数 <b>{allocation.total}</b></span><span>本次领取 <b>{allocation.received}</b></span><span>已上工 <b>{working}</b></span><span className={remaining ? "has-error" : ""}>待分配 <b>{remaining}</b></span><span>圣胡安待命 <b>{idle}</b></span></div>
    <p className="battle-mayor-draft-note">{draft.restored ? "已恢复同一决策的本机草稿。" : "草稿来源：当前棋盘已有布局。"}待命只保留工位容纳不下的人。需要移动人员时，先从原工位减少，再在新工位增加。</p>
    {draft.error && <p className="battle-alert" role="alert">{draft.error}</p>}
    <div className="battle-mayor-grid">{stations.map(target => {
      const amount = draft.values[target.target_id];
      const index = Number(target.target_id.split(":")[1]);
      const icon = target.kind === "building" ? <BuildingIcon kind={player?.buildings[index]?.kind ?? ""} />
        : target.kind === "quarry" ? <QuarryIcon /> : <CropIcon kind={player?.plantations[index]?.kind ?? ""} />;
      return <div className="battle-mayor-station" key={target.target_id} data-target-id={target.target_id} data-staffed={amount > 0}>
        <div>
          <h3 className="battle-icon-label">{icon}{target.label}</h3>
          <small className="battle-mayor-staffing">{amount > 0 && <WorkerIcon />}草稿 {amount}/{target.capacity} · 原有 {target.current}</small>
        </div>
        <div className="battle-mayor-stepper">
          <button aria-label={target.label + "减少1人"} disabled={disabled || amount <= 0} onClick={() => edit(target.target_id, amount - 1)}>−</button>
          <input aria-label={target.label + "人数"} type="number" min={0} max={target.capacity} step={1} value={amount} disabled={disabled} onChange={event => edit(target.target_id, Number(event.target.value))} />
          <button aria-label={target.label + "增加1人"} disabled={disabled || remaining <= 0 || amount >= target.capacity} onClick={() => edit(target.target_id, amount + 1)}>＋</button>
        </div>
      </div>;
    })}</div>
    <div className="battle-mayor-footer"><small>{allocation.can_submit ? remaining ? "将全部可上工人员分配后即可确认。" : "方案已完整，可一次确认提交。" : "服务已暂停，可编辑草稿；继续对局后才能提交。"}</small><button className="battle-primary" disabled={disabled || Boolean(draft.error) || remaining !== 0 || !allocation.can_submit} onClick={() => void submit()}>{saving ? "正在保存完整分配…" : "确认完整分配"}</button></div>
  </section>;
}
