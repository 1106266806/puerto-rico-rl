import type { ReactNode } from "react";
import { BuildingIcon, CropIcon, QuarryIcon } from "./BattleIcons";
import { goods, roles, type BattleView, type BoardArea, type NamedAction } from "./battleTypes";
import TradingHouse from "./TradingHouse";

export const boardAreaNames: Record<BoardArea, string> = {
  roles: "角色牌", plantations: "农田市场", goods: "商品供应",
  trade: "交易厅", shipping: "货船", buildings: "建筑市场",
};

export function boardAreaId(area: BoardArea) { return "battle-board-" + area; }

function BoardChoice({ action, unavailable, current, disabled, onChoose, children }: {
  action?: NamedAction; unavailable?: boolean; current?: boolean; disabled: boolean;
  onChoose: (action: NamedAction) => void; children: ReactNode;
}) {
  const classes = "battle-board-choice" + (action ? " is-actionable" : "")
    + (unavailable ? " is-unavailable" : "") + (current ? " is-current" : "");
  return action
    ? <button type="button" className={classes} aria-label={action.label} disabled={disabled}
        onClick={() => onChoose(action)}>{children}</button>
    : <div className={classes}>{children}</div>;
}

type BoardPanel = { area: BoardArea; content: ReactNode; wide?: boolean };

export default function BattleSharedBoard({ view, actions, activeArea, disabled, onChoose, governor,
  tradeSummary, tradeHighlight, tradeToken }: {
  view: BattleView; actions: NamedAction[]; activeArea?: BoardArea; disabled: boolean;
  onChoose: (action: NamedAction) => void; governor: string;
  tradeSummary: string; tradeHighlight?: number; tradeToken: string;
}) {
  const inArea = (area: BoardArea) => actions.filter(action => action.target?.area === area);
  const at = (area: BoardArea, key: string) => actions.find(action => action.target?.area === area && action.target.key === key);
  const choice = { disabled, onChoose };
  const actionRow = (items: NamedAction[]) => items.length > 0 && <div className="battle-board-actions">
    {items.map(action => <button type="button" className={action.target?.key === "pass" ? "" : "battle-primary"}
      key={action.action_id} disabled={disabled} onClick={() => onChoose(action)}>{action.label}</button>)}
  </div>;
  const options = (area: BoardArea, keys: string[]) => actionRow(actions.filter(action => action.target?.area === area && keys.includes(action.target.key)));
  const roleCards = Object.entries(view.role_doubloon_bonuses).sort(([left], [right]) =>
    Number(Boolean(view.role_availability[right])) - Number(Boolean(view.role_availability[left])));
  const buildRank = (item: BattleView["building_supply"][number]) =>
    item.count <= 0 ? 2 : at("buildings", item.kind) ? 0 : 1;
  const buildings = view.building_supply.slice().sort((left, right) => buildRank(left) - buildRank(right));
  const buildingCards = <div className="battle-market-grid">{buildings.map(item => {
    const action = at("buildings", item.kind);
    const soldOut = item.count <= 0;
    return <BoardChoice key={item.kind} {...choice} action={action} unavailable={soldOut || (activeArea === "buildings" && !action)}>
      <b className="battle-icon-label"><BuildingIcon kind={item.kind} />{item.name}</b>
      <small>{soldOut ? "售罄" : "余 " + item.count} · 标价 {item.cost} · VP {item.vp} · {item.capacity}人</small>
      {action && <span className="battle-choice-note">点击购买</span>}
    </BoardChoice>;
  })}</div>;

  const panels: BoardPanel[] = [
    { area: "roles", wide: true, content: <>
      <h3>角色牌</h3><div className="battle-roles">{roleCards.map(([role, bonus]) => {
        const available = Boolean(view.role_availability[role]);
        return <BoardChoice key={role} {...choice} action={at("roles", role)} unavailable={!available} current={view.current_role === role}>
          <strong>{roles[role] ?? role}</strong><small>金币 {bonus} · {available ? "可选" : "本轮已选"}</small>
        </BoardChoice>;
      })}</div>
    </> },
    { area: "plantations", content: <>
      <h3>农田市场</h3><div className="battle-board-choices">
        {view.visible_plantations.map((good, index) => <BoardChoice key={index} {...choice} action={at("plantations", String(index))}>
          <span className="battle-icon-label"><CropIcon kind={good} />{index + 1} {goods[good] ?? good}</span>
        </BoardChoice>)}
        <BoardChoice {...choice} action={at("plantations", "quarry")} unavailable={view.quarry_supply <= 0}>
          <span className="battle-icon-label"><QuarryIcon />采石场 <b>{view.quarry_supply}</b></span>
        </BoardChoice>
      </div>
      {options("plantations", ["use_hacienda", "use_hospice", "pass"])}
      <small>未来农田与牌堆顺序隐藏</small>
    </> },
    { area: "goods", content: <>
      <h3>商品供应</h3><div className="battle-board-choices">{Object.entries(view.goods_supply).map(([good, count]) =>
        <BoardChoice key={good} {...choice} action={at("goods", good)}>
          <span className="battle-icon-label"><CropIcon kind={good} />{goods[good] ?? good} <b>{count}</b></span>
        </BoardChoice>)}</div>
      {options("goods", ["produce", "pass"])}
    </> },
    { area: "trade", content: <>
      <TradingHouse contents={view.trading_house} summary={tradeSummary} highlightIndex={tradeHighlight} highlightToken={tradeToken} />
      {actionRow(inArea("trade"))}
    </> },
    { area: "shipping", content: <>
      <h3>货船</h3><div className="battle-ships">{view.cargo_ships.map(ship => <div key={ship.ship_id}>
        <b>{ship.load}/{ship.capacity}</b><span className="battle-icon-label">{ship.good && <CropIcon kind={ship.good} />}{ship.good ? goods[ship.good] ?? ship.good : "空船"}</span>
        <meter aria-label={ship.capacity + "格货船装载量"} min={0} max={ship.capacity} value={ship.load} />
        {options("shipping", [String(ship.ship_id)])}
      </div>)}</div>
      {options("shipping", ["wharf", "pass"])}
    </> },
    { area: "buildings", wide: true, content: activeArea === "buildings"
      ? <><h3>建筑市场 · 标价未扣特权与采石场折扣</h3>
          {options("buildings", ["use_university", "pass"])}{buildingCards}</>
      : <details className="battle-market"><summary>建筑市场 · 标价未扣特权与采石场折扣</summary>{buildingCards}</details> },
  ];
  if (activeArea) panels.sort((left, right) => Number(right.area === activeArea) - Number(left.area === activeArea));

  return <section id="battle-shared" aria-labelledby="battle-shared-title" className="battle-board-section">
    <div className="battle-section-heading"><h2 id="battle-shared-title">公共区</h2><small>{governor}</small></div>
    <section className="battle-resources" aria-label="公共资源">
      <div>殖民者供应<strong>{view.colonist_supply}</strong></div><div>殖民船<strong>{view.colonist_ship}</strong></div><div>公共 VP<strong>{view.vp_supply}</strong></div>
    </section>
    <div className="battle-board-grid">{panels.map(({area, content, wide}) =>
      <section key={area} id={boardAreaId(area)} aria-label={boardAreaNames[area]} tabIndex={-1}
        className={"battle-board-target" + (wide || activeArea === area ? " battle-board-wide" : "")}
        data-action-active={activeArea === area}>{content}</section>)}</div>
  </section>;
}
