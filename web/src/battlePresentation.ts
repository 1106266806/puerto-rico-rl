import { events, goods, roles, type BattleView, type CompletedAction, type TradingHouseEffect } from "./battleTypes";
export const PLAYBACK_SPEED_KEY = "puerto-rico-battle-ux-speed-v3";
export const PLAYBACK_SPEEDS = [1, 2, 3, 5] as const;
export const MAX_AI_MICRO_REQUESTS = 26;
export function readPlaybackSpeed(): number {
  try { const value = Number(localStorage.getItem(PLAYBACK_SPEED_KEY)); return PLAYBACK_SPEEDS.some(speed => speed === value) ? value : 2; }
  catch { return 2; }
}
function pairs(value: unknown): [string, number][] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is [string, number] => Array.isArray(item) && item.length === 2 && typeof item[0] === "string" && typeof item[1] === "number");
}
export function allocationTargetLabel(target: string, seat: number | null, view: BattleView): string {
  if (target === "san_juan") return "圣胡安待命";
  const match = /^(building|plantation|quarry):(\d+)$/.exec(target);
  if (!match) return "其他工位";
  const player = view.players.find(item => item.seat === seat);
  const index = Number(match[2]);
  if (match[1] === "quarry") return "采石场" + (index + 1);
  if (match[1] === "plantation") {
    const kind = player?.plantations[index]?.kind;
    return (kind ? goods[kind] ?? kind : "") + "农田" + (index + 1);
  }
  const kind = player?.buildings[index]?.kind;
  return (kind ? view.building_supply.find(item => item.kind === kind)?.name ?? kind : "建筑") + "工位" + (index + 1);
}
export function publicEventText(event: BattleView["events"][number], names: string[], view: BattleView): string {
  const seat = typeof event.player === "number" ? event.player : event.actor;
  const actor = seat == null ? "公共" : names[seat] ?? "座位" + (seat + 1);
  if (event.event_type === "plantation_taken") {
    const kind = typeof event.plantation === "string" ? event.plantation : "";
    const label = kind === "quarry" ? "采石场" : kind ? (goods[kind] ?? kind) + "农田" : "已公开农田";
    return actor + " · 领取" + label;
  }
  if (event.event_type === "goods_produced") {
    const produced = pairs(event.goods).filter(([, amount]) => amount > 0);
    return actor + " · 生产商品：" + (produced.length ? produced.map(([good, amount]) => (goods[good] ?? good) + "×" + amount).join("、") : "本次未产出商品");
  }
  if (event.event_type === "colonists_allocated") {
    const allocations = pairs(event.placements);
    return actor + " · 完整人员分配：" + (allocations.length ? allocations.map(([target, amount]) => allocationTargetLabel(target, seat, view) + " " + amount + "人").join("、") : "无人员可分配");
  }
  if (event.event_type === "good_sold") {
    const good = typeof event.good === "string" ? goods[event.good] ?? event.good : "商品";
    return actor + " · 卖入" + good + (typeof event.doubloons === "number" ? "，收入" + event.doubloons + "钱" : "");
  }
  if (event.event_type === "goods_shipped") {
    const good = typeof event.good === "string" ? goods[event.good] ?? event.good : "商品";
    const ship = typeof event.ship_id === "number" ? (event.ship_id + 1) + "号货船" : "私人码头";
    return actor + " · 装运" + good + "×" + (typeof event.quantity === "number" ? event.quantity : "?") + " → " + ship + (typeof event.victory_points === "number" ? "，获得" + event.victory_points + "VP" : "");
  }
  const fields = Object.entries(event).filter(([key, value]) => ["amount", "quantity", "doubloons", "cost_paid", "bonus_collected", "victory_points", "good", "role", "building"].includes(key) && (typeof value === "string" || typeof value === "number"));
  const values = fields.map(([key, value]) => {
    const label = typeof value === "string" ? goods[value] ?? roles[value] ?? view.building_supply.find(item => item.kind === value)?.name ?? value : String(value);
    return key === "doubloons" || key === "cost_paid" ? label + "钱" : label;
  });
  return actor + " · " + (events[event.event_type] ?? event.event_type) + (values.length ? "：" + values.join(" · ") : "");
}
export function tradeEffectText(effect: TradingHouseEffect, action?: CompletedAction | null, names: string[] = []): string {
  const actor = action ? names[action.actor] ?? "座位" + (action.actor + 1) : "玩家";
  const sale = action?.public_events.find(event => event.event_type === "good_sold" && event.actor === action.actor);
  const revenue = typeof sale?.doubloons === "number" ? "，收入" + sale.doubloons + "钱" : "";
  const sold = effect.sold_good ? actor + "卖入" + (goods[effect.sold_good] ?? effect.sold_good) + revenue + "；" : "";
  if (effect.cleared) return sold + (effect.filled_then_cleared ? "交易厅已满4/4，阶段结束自动清空（" : "交易厅阶段结束自动清空（") + effect.full_contents.map(good => goods[good] ?? good).join("、") + "），货物返还供应，当时恢复0/4。";
  return sold + "本次结算后占用" + effect.after.length + "/4。";
}
export function actionPresentation(action: CompletedAction, names: string[], view: BattleView): string[] {
  const lines = action.public_events.map(event => event.event_type === "colonists_allocated" && action.allocation_details
    ? (names[action.actor] ?? "座位" + (action.actor + 1)) + " · 完整人员分配：" + (action.allocation_details.length ? action.allocation_details.map(target => target.label + " " + target.amount + "人").join("、") : "无人员可分配")
    : publicEventText(event, names, view));
  if (action.semantic_action.action_type === "submit_storage_plan") {
    const stored = pairs(action.semantic_action.goods_by_type);
    lines.push((names[action.actor] ?? "玩家") + " · 仓储保留：" + (stored.length ? stored.map(([good, amount]) => (goods[good] ?? good) + "×" + amount).join("、") : "未保留商品"));
  }
  for (const effect of action.display_effects) if (effect.kind === "TRADING_HOUSE") lines.push(tradeEffectText(effect, action, names));
  return lines.length ? lines : [action.label];
}
