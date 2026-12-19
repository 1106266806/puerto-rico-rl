export type BoardArea = "roles" | "plantations" | "goods" | "trade" | "shipping" | "buildings";
export type NamedAction = { action_id: number; label: string; target?: { area: BoardArea; key: string } };
export type BattlePlayer = {
  seat: number; name: string; doubloons: number; secret_vp: number | null;
  goods: Record<string, number>; plantations: { kind: string; colonists: number }[];
  quarries: { colonists: number }[]; buildings: { kind: string; colonists: number }[];
  san_juan_colonists: number; selected_role: string | null;
};
export type BattleView = {
  initial_governor?: number; public_chips?: Record<string, number>; market_reveals?: Record<string, number>;
  draw_count?: number; discard_count?: number;
  round: number; governor: number; current_actor: number | null; current_role: string | null;
  role_availability: Record<string, boolean>; role_doubloon_bonuses: Record<string, number>;
  visible_plantations: string[]; quarry_supply: number; colonist_supply: number;
  colonist_ship: number; vp_supply: number; goods_supply: Record<string, number>;
  trading_house: string[]; cargo_ships: { ship_id: number; capacity: number; load: number; good: string | null }[];
  building_supply: { kind: string; name: string; count: number; cost: number; vp: number; capacity: number; city_spaces?: number }[];
  players: BattlePlayer[]; events: { event_type: string; actor: number | null; [key: string]: unknown }[];
  game_over: boolean; final_scores?: Record<string, number>; ranking_groups?: number[][];
};
export type BattleGame = {
  match_report?: "saved" | "failed";
  game_id: string; branch_id: string; revision: number; decision_seq: number; journal_revision?: number; annotations_revision?: number;
  mode: "H1_A3" | "H3_A1"; seat_sources: string[]; seat_names: string[];
  model: { model_id: string; checkpoint_sha256: string; inference_mode: string };
  display_mode: string; paused: boolean; actor: number | null; bot_pending: boolean;
  actions: NamedAction[];
  allocation?: ColonistAllocation | null; last_actions?: (CompletedAction | null)[];
  storage?: CaptainStorage | null;
  last_completed_action?: CompletedAction | null; last_trading_action?: CompletedAction | null; display_effects?: TradingHouseEffect[];
  human_decisions: { sequence: number; label: string; actor?: number; submitter?: string; source?: string }[];
  annotations: { sequence?: number; target_seq?: number; text: string; submitter?: string }[];
  parent?: { game_id?: string; checkpoint_seq?: number; [key: string]: unknown } | null;
  micro: null | {
    kind: string; index: number; values: number[]; remaining?: number; total?: number;
    targets?: { label: string; capacity: number }[]; goods?: string[]; current?: number[];
  };
  view: BattleView;
};
export type RegisteredModel = {
  model_id: string; name?: string; label?: string; available?: boolean; default?: boolean; reason?: string; checkpoint_sha256?: string;
};
export const roles: Record<string, string> = { settler: "移民", mayor: "市长", builder: "建筑师", craftsman: "工匠", trader: "商人", captain: "船长", prospector: "淘金者" };
export const goods: Record<string, string> = { corn: "玉米", indigo: "靛蓝", sugar: "糖", tobacco: "烟草", coffee: "咖啡" };
export const events: Record<string, string> = { role_chosen: "选择角色", role_bonus_collected: "领取角色钱", plantation_taken: "领取农田", building_built: "建造建筑", colonists_allocated: "分配殖民者", goods_produced: "生产商品", good_sold: "出售商品", goods_shipped: "装运商品", victory_points_earned: "获得筹码VP", cargo_ship_cleared: "货船卸货", game_end_triggered: "触发终局", game_ended: "终局结算", action_passed: "跳过可选行动", round_ended: "本轮结束" };


export type AllocationTarget = {
  target_id: string; label: string; kind: string; capacity: number; current: number; initial: number;
};
export type ColonistAllocation = {
  allocation_key: string; decision_key: string; actor: number; total: number; received: number; initial_unassigned: number;
  can_submit: boolean; targets: AllocationTarget[];
};
export type CaptainStorage = {
  actor: number; goods: string[]; current: number[]; values: number[];
  index: number; plans: number[][]; can_submit: boolean;
};
export type TradingHouseEffect = {
  kind: "TRADING_HOUSE"; before: string[]; sold_good: string | null; after: string[];
  filled_then_cleared: boolean; cleared: boolean; full_contents: string[];
};
export type CompletedAction = {
  actor: number; source: string; submitter: string; sequence: number; label: string; round: number;
  phase: string | null; role: string | null; semantic_action: Record<string, unknown>;
  allocation_details?: { target_id: string; label: string; amount: number }[];
  public_events: BattleView["events"]; display_effects: TradingHouseEffect[];
};
