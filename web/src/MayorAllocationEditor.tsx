import { type ReactNode, useState } from "react";
import type { BattleGame, ColonistAllocation } from "./battleTypes";

export const MAYOR_DRAFT_PREFIX = "puerto-rico-battle-ux-mayor-draft-v3:";
export type MayorPlacements = { target_id: string; amount: number }[];
export type MayorStation = { amount: number; capacity: number; controls: ReactNode };
export type MayorStationFor = (targetId: string) => MayorStation | undefined;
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
export default function MayorAllocationEditor({ game, allocation, locked, readOnly, onSubmit, children }: {
  game: BattleGame; allocation: ColonistAllocation; locked: boolean; readOnly: boolean;
  onSubmit: (placements: MayorPlacements) => Promise<boolean>;
  children: (stationFor: MayorStationFor) => ReactNode;
}) {
  const identity = mayorDraftIdentity(game, allocation);
  const [draft, setDraft] = useState(() => readDraft(identity, allocation));
  const [saving, setSaving] = useState(false);
  const baseline = initialValues(allocation);
  const stations = allocation.targets.filter(target => target.target_id !== "san_juan");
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
  const stationFor: MayorStationFor = targetId => {
    const target = stations.find(item => item.target_id === targetId);
    if (!target) return undefined;
    const amount = draft.values[targetId];
    return { amount, capacity: target.capacity, controls: <div className="battle-mayor-stepper">
      <button type="button" aria-label={target.label + "减少1人"} disabled={disabled || amount <= 0} onClick={() => edit(targetId, amount - 1)}>−</button>
      <input aria-label={target.label + "人数"} type="number" min={0} max={target.capacity} step={1} value={amount} disabled={disabled} onChange={event => edit(targetId, Number(event.target.value))} />
      <button type="button" aria-label={target.label + "增加1人"} disabled={disabled || remaining <= 0 || amount >= target.capacity} onClick={() => edit(targetId, amount + 1)}>＋</button>
    </div> };
  };
  return <section id="battle-mayor-board" className="battle-mayor-board" tabIndex={-1} aria-label="市长整单分配">
    <div className="battle-mayor-heading"><h4>市长 · 分配殖民者</h4><button type="button" disabled={disabled} onClick={reset}>恢复棋盘布局</button></div>
    <div className="battle-mayor-totals"><span>总人数 <b>{allocation.total}</b></span><span>本次领取 <b>{allocation.received}</b></span><span>已上工 <b>{working}</b></span><span className={remaining ? "has-error" : ""} aria-live="polite">待分配 <b>{remaining}</b></span><span>圣胡安待命 <b>{idle}</b></span></div>
    <p className="battle-mayor-draft-note">{draft.restored ? "已恢复同一决策的本机草稿。" : "确认前为本机草稿。"}移动工人时先减后加，多余工人自动待命。</p>
    {draft.error && <p className="battle-alert" role="alert">{draft.error}</p>}
    {children(stationFor)}
    <div className="battle-mayor-footer"><small>{allocation.can_submit ? remaining ? "将全部可上工人员分配后即可确认。" : "方案已完整，可一次确认提交。" : "服务已暂停，可编辑草稿；继续对局后才能提交。"}</small><button className="battle-primary" disabled={disabled || Boolean(draft.error) || remaining !== 0 || !allocation.can_submit} onClick={() => void submit()}>{saving ? "正在保存完整分配…" : "确认完整分配"}</button></div>
  </section>;
}
