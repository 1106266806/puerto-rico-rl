import { type ReactNode, useState } from "react";
import type { BattleGame, ColonistAllocation } from "./battleTypes";

export const MAYOR_DRAFT_PREFIX = "puerto-rico-battle-ux-mayor-draft-v3:";
export type MayorPlacements = { target_id: string; amount: number }[];
export type MayorStation = { amount: number; capacity: number; controls: ReactNode };
export type MayorStationFor = (targetId: string) => MayorStation | undefined;
// The service accepts a headcount per site. Local display positions let a player
// choose any circle on a multi-worker building without the token jumping left.
type Positions = Record<string, number[]>;
type DraftRecord = { positions?: Positions; version: 1; identity: string; decision_key: string; source: "CURRENT_BOARD_DRAFT"; values: Record<string, number> };
export function mayorDraftIdentity(game: Pick<BattleGame, "game_id" | "branch_id" | "decision_seq">, allocation: ColonistAllocation): string {
  return JSON.stringify({ allocation_key: allocation.allocation_key, game: game.game_id, branch: game.branch_id, sequence: game.decision_seq, actor: allocation.actor, total: allocation.total,
    targets: allocation.targets.map(target => [target.target_id, target.capacity, target.initial, target.current]) });
}
function initialValues(allocation: ColonistAllocation): Record<string, number> {
  const capacity = allocation.targets.filter(target => target.target_id !== "san_juan").reduce((sum, target) => sum + target.capacity, 0);
  return Object.fromEntries(allocation.targets.map(target => [target.target_id, target.target_id === "san_juan" ? Math.max(0, allocation.total - capacity) : target.initial]));
}
function readDraft(identity: string, allocation: ColonistAllocation): {
  values: Record<string, number>; positions?: Positions; restored: boolean; error: string
} {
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
    const positions: Positions = {};
    for (const target of allocation.targets) {
      const saved = value.positions?.[target.target_id];
      if (Array.isArray(saved) && saved.length === value.values[target.target_id] &&
          new Set(saved).size === saved.length &&
          saved.every(i => Number.isInteger(i) && i >= 0 && i < target.capacity)) {
        positions[target.target_id] = saved;
      }
    }
    return { values: value.values, positions, restored: true, error: "" };
  } catch (caught) { return { values: baseline, restored: false, error: caught instanceof Error ? caught.message : "本机草稿读取失败。" }; }
}
type DraftProps = {
  game: BattleGame; allocation: ColonistAllocation; locked: boolean; readOnly: boolean;
  onSubmit: (placements: MayorPlacements) => Promise<boolean>;
};

export function useMayorDraft({ game, allocation, locked, readOnly, onSubmit }: DraftProps) {
  const identity = mayorDraftIdentity(game, allocation);
  const [draft, setDraft] = useState(() => readDraft(identity, allocation));
  const [saving, setSaving] = useState(false);
  const baseline = initialValues(allocation);
  const stations = allocation.targets.filter(target => target.target_id !== "san_juan");
  const working = stations.reduce((sum, target) => sum + draft.values[target.target_id], 0);
  const idle = baseline.san_juan ?? 0;
  const remaining = allocation.total - idle - working;
  const disabled = locked || readOnly || saving;
  const persist = (values: Record<string, number>, positions?: Positions) => {
    const record: DraftRecord = { version: 1, identity, decision_key: allocation.decision_key, source: "CURRENT_BOARD_DRAFT", values, positions };
    const raw = JSON.stringify(record);
    localStorage.setItem(MAYOR_DRAFT_PREFIX + identity, raw);
    if (localStorage.getItem(MAYOR_DRAFT_PREFIX + identity) !== raw) throw new Error("草稿保存后读回失败，尚未发送分配。");
    return raw;
  };
  const occupied = (id: string) => draft.positions?.[id] ?? Array.from({length: draft.values[id]}, (_, i) => i);
  const edit = (targetId: string, value: number, slots?: number[]) => {
    const target = stations.find(item => item.target_id === targetId);
    if (disabled || !target || !Number.isInteger(value) || value < 0 || value > target.capacity || value - draft.values[targetId] > remaining) return;
    const values = { ...draft.values, [targetId]: value };
    const positions = { ...draft.positions };
    if (slots) positions[targetId] = slots;
    else delete positions[targetId];
    try { persist(values, positions); setDraft({ values, positions, restored: false, error: "" }); }
    catch (caught) { setDraft({ values, positions, restored: false, error: caught instanceof Error ? caught.message : "草稿保存失败，尚未提交。" }); }
  };
  const toggle = (id: string, index: number) => {
    const target = stations.find(t => t.target_id === id);
    if (!target || !Number.isInteger(index) || index < 0 || index >= target.capacity) return;
    const before = occupied(id);
    const next = before.includes(index) ? before.filter(i => i !== index) : [...before, index];
    edit(id, next.length, next);
  };
  const reset = () => {
    if (disabled) return;
    try { persist(baseline); setDraft({ values: baseline, restored: false, error: "" }); }
    catch (caught) { setDraft({ values: baseline, restored: false, error: caught instanceof Error ? caught.message : "草稿保存失败。" }); }
  };
  const canSubmit = !disabled && !draft.error && remaining === 0 && allocation.can_submit;
  const submit = async () => {
    if (!canSubmit) return;
    setSaving(true);
    try {
      const raw = persist(draft.values, draft.positions);
      const placements = allocation.targets.map(target => ({ target_id: target.target_id, amount: draft.values[target.target_id] }));
      const committed = await onSubmit(placements);
      if (committed && localStorage.getItem(MAYOR_DRAFT_PREFIX + identity) === raw) localStorage.removeItem(MAYOR_DRAFT_PREFIX + identity);
    } catch (caught) { setDraft(current => ({ ...current, error: caught instanceof Error ? caught.message : "分配未确认，请保留草稿。" })); }
    finally { setSaving(false); }
  };
  return { draft, stations, working, idle, remaining, disabled, saving, reset, submit, canSubmit, edit, toggle, occupied };
}
export type MayorDraft = ReturnType<typeof useMayorDraft>;

export default function MayorAllocationEditor({ children, ...props }: DraftProps & {
  children: (stationFor: MayorStationFor) => ReactNode;
}) {
  const { allocation } = props;
  const { draft, stations, working, idle, remaining, disabled, saving, reset, submit, canSubmit, edit } = useMayorDraft(props);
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
    <div className="battle-mayor-footer"><small>{allocation.can_submit ? remaining ? "将全部可上工人员分配后即可确认。" : "方案已完整，可一次确认提交。" : "服务已暂停，可编辑草稿；继续对局后才能提交。"}</small><button className="battle-primary" disabled={!canSubmit} onClick={() => void submit()}>{saving ? "正在保存完整分配…" : "确认完整分配"}</button></div>
  </section>;
}
