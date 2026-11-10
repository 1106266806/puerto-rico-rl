export const BATTLE_LAST = "puerto-rico-battle-ux-session-v3";
export const BATTLE_PENDING = "puerto-rico-battle-ux-pending-v3";
export const BATTLE_EXITED = "puerto-rico-battle-ux-exited-v3";
export const BATTLE_NAVIGATION = "puerto-rico-battle-ux-navigation-v3";

export function resetBrowserSaves(resetId: string | undefined) {
  if (!resetId) return;
  const marker = "puerto-rico-battle-save-reset";
  if (localStorage.getItem(marker) === resetId) return;
  for (const key of [BATTLE_LAST, BATTLE_PENDING, BATTLE_EXITED, BATTLE_NAVIGATION]) {
    localStorage.removeItem(key);
  }
  for (let index = localStorage.length - 1; index >= 0; index--) {
    const key = localStorage.key(index);
    if (key?.startsWith("puerto-rico-battle-ux-mayor-draft-v3:")
      || key?.startsWith("puerto-rico-battle-ux-captain-draft-v1:")) localStorage.removeItem(key);
  }
  localStorage.setItem(marker, resetId);
}
export type PendingRequest = {
  version: 2; game_id: string | null; path: string; kind: string;
  body: Record<string, unknown>; created_at: string;
};
export class BattleApiError extends Error {
  constructor(message: string, public readonly status: number, public readonly code?: string, public readonly requestId?: string, public readonly terminalRejected = false) { super(message); }
}
export function readPending(): PendingRequest | null {
  const raw = localStorage.getItem(BATTLE_PENDING);
  if (!raw) return null;
  const value = JSON.parse(raw) as PendingRequest;
  if (value.version !== 2 || typeof value.path !== "string" || !value.body || typeof value.body.request_id !== "string") {
    throw new Error("待确认请求损坏。已保留原记录，请停止提交并核验本机数据。");
  }
  return value;
}
export function persistPending(value: PendingRequest): void {
  const raw = JSON.stringify(value);
  localStorage.setItem(BATTLE_PENDING, raw);
  if (localStorage.getItem(BATTLE_PENDING) !== raw) throw new Error("本机请求保存后读回失败，未发送请求。");
}
export function clearAcknowledged(requestId: string): void {
  const saved = readPending();
  if (saved?.body.request_id === requestId) localStorage.removeItem(BATTLE_PENDING);
}
export async function battleApi<T>(path: string, body?: Record<string, unknown>): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const response = await fetch(path, {
      method: body ? "POST" : "GET", signal: controller.signal,
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    let value: unknown;
    try { value = await response.json(); } catch { throw new Error("服务未返回有效对局记录。保留待确认请求后可重试。"); }
    if (!response.ok) {
      const failure = value as { detail?: string | { message?: string; code?: string }; code?: string; request_id?: string; request_status?: string; terminal?: boolean };
      const detail = failure.detail;
      throw new BattleApiError(typeof detail === "string" ? detail : detail?.message ?? "请求失败，已保留待确认记录。", response.status, failure.code ?? (typeof detail === "object" ? detail?.code : undefined), failure.request_id, failure.request_status === "REJECTED" && failure.terminal === true);
    }
    return value as T;
  } finally { clearTimeout(timer); }
}

type SnapshotCursor = { game_id: string; revision: number; decision_seq: number; journal_revision?: number; annotations_revision?: number; annotations: unknown[] };
export function snapshotIsOlder(previous: SnapshotCursor | null, value: SnapshotCursor): boolean {
  if (!previous || previous.game_id !== value.game_id) return false;
  if (previous.revision !== value.revision) return previous.revision > value.revision;
  if (previous.decision_seq !== value.decision_seq) return previous.decision_seq > value.decision_seq;
  return (previous.journal_revision ?? 0) > (value.journal_revision ?? 0)
    || (previous.annotations_revision ?? previous.annotations.length) > (value.annotations_revision ?? value.annotations.length);
}
