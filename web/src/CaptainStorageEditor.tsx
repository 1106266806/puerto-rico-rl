import { useState } from "react";
import { CropIcon } from "./BattleIcons";
import { goods, type BattleGame, type CaptainStorage } from "./battleTypes";

const DRAFT_PREFIX = "puerto-rico-battle-ux-captain-draft-v1:";

export function captainDraftIdentity(game: BattleGame, storage: CaptainStorage) {
  return JSON.stringify([game.game_id, game.branch_id, game.decision_seq - storage.index, storage.actor, storage.current]);
}

function canComplete(storage: CaptainStorage, kept: number[]) {
  return storage.plans.some(plan => kept.every((amount, index) =>
    (amount === 0 && index >= storage.index) || plan[index] === amount));
}

function initialDraft(key: string, storage: CaptainStorage) {
  const baseline = storage.goods.map((_, index) => index < storage.index ? storage.values[index] : 0);
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return { kept: baseline, restored: false, error: "" };
    const kept: unknown = JSON.parse(raw);
    if (!Array.isArray(kept) || kept.length !== baseline.length || kept.some((amount, index) =>
      !Number.isInteger(amount) || amount < 0 || amount > storage.current[index]
      || (index < storage.index && amount !== baseline[index])) || !canComplete(storage, kept)) {
      return { kept: baseline, restored: false, error: "" };
    }
    return { kept, restored: true, error: "" };
  } catch {
    return { kept: baseline, restored: false, error: "本机草稿无法读取。请重新勾选。" };
  }
}

export default function CaptainStorageEditor({ identity, storage, locked, onSubmit }: {
  identity: string; storage: CaptainStorage; locked: boolean; onSubmit: (kept: number[]) => Promise<boolean>;
}) {
  const key = DRAFT_PREFIX + identity;
  const [draft, setDraft] = useState(() => initialDraft(key, storage));
  const [saving, setSaving] = useState(false);
  const disabled = locked || saving;
  const complete = storage.plans.some(plan => plan.every((amount, index) => draft.kept[index] === amount));
  const keptTotal = draft.kept.reduce((sum, amount) => sum + amount, 0);
  const discarded = storage.current.reduce((sum, amount) => sum + amount, 0) - keptTotal;
  const persist = (kept: number[]) => {
    const raw = JSON.stringify(kept);
    localStorage.setItem(key, raw);
    if (localStorage.getItem(key) !== raw) throw new Error("本机草稿保存后读回失败。");
    return raw;
  };
  const select = (kept: number[]) => {
    if (disabled || !canComplete(storage, kept)) return;
    try {
      persist(kept);
      setDraft({ kept, restored: false, error: "" });
    } catch {
      setDraft(current => ({ ...current, error: "本机草稿保存失败。" }));
    }
  };
  const submit = async () => {
    if (disabled || !complete || !storage.can_submit) return;
    setSaving(true);
    try {
      const raw = persist(draft.kept);
      if (await onSubmit(draft.kept) && localStorage.getItem(key) === raw) localStorage.removeItem(key);
    } catch {
      setDraft(current => ({ ...current, error: "保留方案未确认，请核验保存状态。" }));
    } finally { setSaving(false); }
  };

  return <section id="battle-captain-storage" className="battle-storage-board" aria-label="船长保留货物" tabIndex={-1}>
    <h4>船长 · 保留货物</h4>
    <p>{draft.restored ? "已恢复本机草稿。" : "勾选要保留的货物，确认后结算。"}{storage.index > 0 && "之前已记录的数量保留，继续选择其余货物。"}</p>
    <div className="battle-goods is-storage-choice">{storage.goods.map((good, index) => {
      const name = goods[good] ?? good;
      const fixed = index < storage.index;
      const choices = [...new Set(storage.plans.map(plan => plan[index]).filter(amount => amount > 0))].sort((a, b) => a - b);
      return <div className={"battle-storage-good" + (draft.kept[index] > 0 ? " is-assigned" : "")} key={good} data-good={good}>
        <CropIcon kind={good} /><strong>{name}</strong><small>现有 {storage.current[index]} 桶</small>
        {fixed ? <small>已记录 {draft.kept[index]} 桶</small> : choices.length ? <div className="battle-storage-options">{choices.map(amount => {
          const checked = draft.kept[index] === amount;
          const kept = draft.kept.map((n, i) => i === index ? checked ? 0 : amount : n);
          return <label key={amount}>
            <input type="checkbox" checked={checked} disabled={disabled || !canComplete(storage, kept)}
              aria-label={amount === 1 ? `保留1桶${name}` : `整种保留${name}（${amount}桶）`}
              onChange={() => select(kept)} />{amount === 1 ? "留 1 桶" : `整种保留（${amount}桶）`}
          </label>;
        })}</div> : <small>无可选保留</small>}
      </div>;
    })}</div>
    {draft.error && <p role="alert" className="battle-alert">{draft.error}</p>}
    <div className="battle-storage-footer">
      <small aria-live="polite">保留 {keptTotal} 桶 · 弃置 {discarded} 桶{!storage.can_submit && " · 继续对局后可提交"}</small>
      <button type="button" className="battle-primary" disabled={disabled || !complete || !storage.can_submit} onClick={() => void submit()}>
        {saving ? "正在保存保留方案…" : "确认保留方案"}
      </button>
    </div>
  </section>;
}
