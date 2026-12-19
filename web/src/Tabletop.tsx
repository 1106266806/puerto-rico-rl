import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  goods,
  roles,
  type BattleGame,
  type BattlePlayer,
  type NamedAction,
  type BoardArea,
  type ColonistAllocation,
} from "./battleTypes";
import { actionPresentation, PLAYBACK_SPEEDS } from "./battlePresentation";
import {
  mayorDraftIdentity,
  useMayorDraft,
  type MayorDraft,
  type MayorPlacements,
} from "./MayorAllocationEditor";
import css from "./tabletop.css?inline";

type Props = {
  game: BattleGame;
  editing: boolean;
  disabled: boolean;
  status: string;
  actions: NamedAction[];
  choose: (action: NamedAction) => void;
  editor: string;
  allocation: ColonistAllocation | null;
  onAllocation: (placements: MayorPlacements) => Promise<boolean>;
  edit: () => void;
  playback: boolean;
  togglePlayback: () => void;
  step: () => void;
  speed: number;
  changeSpeed: (speed: number) => void;
  submitter: "HUMAN" | "REFEREE";
  setSubmitter: (source: "HUMAN" | "REFEREE") => void;
  exit: () => void;
  classic: () => void;
  presentation: string[];
};
const crops = Object.keys(goods);
const colors = ["#ffbf14", "#3456c2", "#fffdf1", "#a65b24", "#46211b"];
const badges = ["#934730", "#346679", "#657139", "#17594c"];
const descriptions = ["选土地", "分工人", "买建筑", "生产", "卖货", "装船", "拿金币"];
const specialties = [
  "可改拿采石场",
  "可额外拿一名工人",
  "建筑减免一金",
  "可多取一份本次生产的货物",
  "售货时额外获得一金",
  "首次装船额外获得一分",
  "领取一金",
];
const range = (n: number) => Array.from({ length: n }, (_, i) => i);
const vars = (s: Record<string, string | number>) => s as CSSProperties;
function picture(i: number) {
  return vars({ "--x": ((i % 4) * 100) / 3 + "%", "--y": (Math.floor(i / 4) * 100) / 3 + "%" });
}
function building(kind: string) {
  if (kind.includes("market")) return 6;
  if (kind.includes("indigo")) return 7;
  if (kind.includes("sugar") || kind === "factory") return 8;
  if (kind.includes("warehouse") || kind === "construction_hut") return 9;
  if (kind.includes("coffee") || kind.includes("tobacco")) return 10;
  return 11;
}
function field(kind: string) {
  const i = crops.indexOf(kind);
  if (i < 0) return { "data-quarry": "", style: picture(5), title: "采石场" };
  return {
    "data-field": i,
    title: goods[kind],
    style: vars({
      "--cx": i % 2 ? "98.7%" : "1.3%",
      "--cy": [1, 50, 99][Math.floor(i / 2)] + "%",
      "--crop": colors[i],
    }),
  };
}
function Gem({ kind }: { kind: string }) {
  return (
    <i className="gem" title={goods[kind]}>
      <i className="hex" style={vars({ "--c": colors[crops.indexOf(kind)] })} />
    </i>
  );
}
function Slots({ count, capacity }: { count: number; capacity: number }) {
  return (
    <div className="discbar" aria-label={`已上工 ${count} / ${capacity}`}>
      {range(capacity).map((i) => (
        <i key={i} className={i < count ? "disc" : "hole"} />
      ))}
    </div>
  );
}
function WorkCircles({ draft, id }: { draft: MayorDraft; id: string }) {
  const target = draft.stations.find((item) => item.target_id === id);
  if (!target) return null;
  const filled = draft.occupied(id);
  return (
    <div className="discbar work-circles" role="group" aria-label={target.label} data-target-id={id}>
      {range(target.capacity).map((index) => {
        const staffed = filled.includes(index);
        const blocked = !staffed && draft.remaining === 0;
        const text = staffed ? "取下工人" : blocked ? "请先取下一名工人" : "放上工人";
        return (
          <button
            type="button"
            key={index}
            aria-pressed={staffed}
            aria-label={target.label + " 第" + (index + 1) + "工位 · " + text}
            title={text}
            disabled={draft.disabled || blocked}
            onClick={() => draft.toggle(id, index)}
          >
            <i aria-hidden="true" className={staffed ? "disc" : "hole"} />
          </button>
        );
      })}
    </div>
  );
}
function AllocationBar({ draft, received }: { draft: MayorDraft; received: number }) {
  return (
    <div className="allocation-bar" role="group" aria-label="市长配工">
      <b>市长配工</b>
      <small>新领 {received}</small>
      <span aria-live="polite" className="allocation-left">
        <i aria-hidden="true" className="disc" />
        待分配 <b>{draft.remaining}</b>
      </span>
      <small>已上工 {draft.working}</small>
      <button
        className="push"
        type="button"
        onClick={draft.reset}
        disabled={draft.disabled}
        title="恢复本轮配工前的布局"
      >
        重置
      </button>
      <button
        className="finish"
        type="button"
        disabled={!draft.canSubmit}
        onClick={() => void draft.submit()}
      >
        {draft.saving ? "提交中…" : "确认分配"}
      </button>
    </div>
  );
}
function Hull({ id }: { id: number }) {
  const path = "M40 2 Q76 16 78 50 L76 115 Q75 129 65 130 L15 130 Q5 129 4 115 L2 50 Q4 16 40 2Z";
  return (
    <svg viewBox="0 0 80 132" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <pattern id={"wood" + id} width="10" height="12" patternUnits="userSpaceOnUse">
          <rect width="10" height="12" fill="#d89d59" />
          <path d="M0 0H10 M0 7H10" stroke="#9a5d2c" />
          <path d="M0 1H10 M0 8H10" stroke="#f5ce89" />
        </pattern>
      </defs>
      <path d={path} fill={`url(#wood${id})`} stroke="#f9d791" strokeWidth="3" />
      <path d={path} fill="none" stroke="#653419" strokeWidth="2" />
      <path d={path} transform="translate(4 6) scale(.9 .92)" fill="none" stroke="#904d21" strokeWidth="3" />
      <path d="M40 3V14" stroke="#613218" strokeWidth="3" />
    </svg>
  );
}
function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const node = ref.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <h2 className="top">
        {title}
        <button className="action push" onClick={close}>
          关闭 ×
        </button>
      </h2>
      <div>{children}</div>
    </dialog>
  );
}

// Isolate the board's viewport units, native dialogs and styles from the original control panel.
// React owns both surfaces. There is no second network client or game state in the frame.
export default function Tabletop(props: Props) {
  const [doc, setDoc] = useState<Document | null>(null);
  return (
    <>
      <iframe
        inert={props.editing}
        className="table-frame"
        title="桌游对战"
        srcDoc={'<!doctype html><html lang="zh-CN"><head><title>桌游对战</title></head><body></body></html>'}
        onLoad={(e) => setDoc(e.currentTarget.contentDocument)}
      />
      {doc &&
        createPortal(
          <>
            <style>{css}</style>
            <Desk {...props} />
          </>,
          doc.body,
        )}
    </>
  );
}

export function Desk(props: Props) {
  const { game, allocation } = props;
  if (
    allocation &&
    !game.bot_pending &&
    game.actor === allocation.actor &&
    game.seat_sources[allocation.actor] === "HUMAN"
  ) {
    return <MayorDesk key={mayorDraftIdentity(game, allocation)} {...props} allocation={allocation} />;
  }
  return <Board {...props} />;
}

function MayorDesk(props: Props & { allocation: ColonistAllocation }) {
  const draft = useMayorDraft({
    game: props.game,
    allocation: props.allocation,
    locked: props.disabled,
    readOnly: props.game.paused,
    onSubmit: props.onAllocation,
  });
  return <Board {...props} mayor={draft} />;
}

function Board(props: Props & { mayor?: MayorDraft }) {
  const { mayor } = props;
  const { game, disabled, actions, editor } = props;
  const { view: v, actor, seat_names: names } = game;
  const start = v.initial_governor ?? 0;
  const order = (s: number) => (s - start + 4) % 4;
  const players = v.players.slice().sort((a, b) => order(a.seat) - order(b.seat));
  const human = (s: number) => game.seat_sources[s] === "HUMAN";
  const me =
    players.find((p) => p.seat === actor && human(p.seat)) ??
    players.find((p) => human(p.seat)) ??
    players[0];
  const [popup, show] = useState("");
  const [dismissed, dismiss] = useState(-1);
  const at = (area: BoardArea, key: string) =>
    actions.find((a) => a.target?.area === area && a.target.key === key);
  const shopTurn = actions.some((a) => a.target?.area === "buildings");
  const panel = popup || (shopTurn && dismissed !== game.decision_seq ? "shop" : "");
  const close = () => {
    show("");
    dismiss(game.decision_seq);
  };
  const play = (action: NamedAction) => {
    if (disabled || game.bot_pending || !actions.includes(action)) return;
    close();
    props.choose(action);
  };
  const bind = (a: NamedAction | undefined, base = "", fallback?: () => void) => ({
    className: base + (a ? " live" : ""),
    disabled: a ? disabled : !fallback,
    title: a?.label,
    onClick: a ? () => play(a) : fallback,
    ...(a ? { "data-action": a.action_id, "aria-label": a.label } : {}),
  });
  const catalog = new Map(v.building_supply.map((b) => [b.kind, b]));
  const buildingPoints = (p: BattlePlayer) =>
    p.buildings.reduce((n, b) => n + (catalog.get(b.kind)?.vp ?? 0), 0);
  const chips = (p: BattlePlayer) => (p === me ? p.secret_vp : v.public_chips?.[String(p.seat)]);
  const score = (p: BattlePlayer) => {
    const amount = chips(p);
    return v.final_scores?.[String(p.seat)] ?? (amount == null ? "—" : amount + buildingPoints(p));
  };
  const stats = (p: BattlePlayer) => (
    <>
      <span className="push" />
      <i className="coin">$</i>
      <b>{p.doubloons}</b>
      <i className="vp">VP</i>
      <b>{score(p)}</b>
    </>
  );
  const badge = (s: number) => (
    <span
      className="badge"
      title={names[s] + " · 初始顺位 " + (order(s) + 1)}
      style={vars({ "--b": badges[order(s)] })}
    >
      {names[s]}
    </span>
  );
  function stock(p: BattlePlayer, active = false) {
    return (
      <div className="stock">
        {crops.map((g) => {
          const contents = (
            <>
              <Gem kind={g} />
              {active ? goods[g] : ""} {p.goods[g] ?? 0}
            </>
          );
          const a = active && (at("trade", g) ?? at("goods", g));
          return a ? (
            <button key={g} {...bind(a)}>
              {contents}
            </button>
          ) : (
            <span key={g} title={goods[g]}>
              {contents}
            </span>
          );
        })}
      </div>
    );
  }
  const land = (p: BattlePlayer) => [
    ...p.plantations.map((tile, index) => ({ ...tile, targetId: "plantation:" + index })),
    ...p.quarries.map((q, index) => ({ ...q, kind: "quarry", targetId: "quarry:" + index })),
  ];
  function city(p: BattlePlayer) {
    return p.buildings.flatMap((b, index) => {
      const spec = catalog.get(b.kind);
      return range(spec?.city_spaces ?? 1).map((_, i) => ({
        ...b,
        // Two-space buildings have one allocation target. Keep the engine's building index.
        targetId: "building:" + index,
        capacity: i ? 0 : (spec?.capacity ?? 1),
      }));
    });
  }
  function board(p: BattlePlayer, isCity: boolean, interactive = false) {
    const tiles = isCity ? city(p) : land(p);
    return (
      <div className="grid">
        {range(12).map((i) => {
          const tile = tiles[i];
          if (!tile)
            return (
              <div key={i} className="empty">
                ＋
              </div>
            );
          const spec = isCity ? catalog.get(tile.kind) : null;
          const capacity = "capacity" in tile ? Number(tile.capacity) : 1;
          const label = spec?.name ?? goods[tile.kind] ?? "采石场";
          const draft = p === me ? mayor : undefined;
          const count = draft?.draft.values[tile.targetId] ?? tile.colonists;
          return (
            <div className="tile" key={i} title={label + " · " + count + " 人"}>
              <div
                className="art"
                {...(isCity ? { style: picture(building(tile.kind)) } : field(tile.kind))}
              />
              <div className="label">
                {label}
                {capacity === 0 ? " · 续" : ""}
              </div>
              {capacity > 0 &&
                (interactive && draft ? (
                  <WorkCircles draft={draft} id={tile.targetId} />
                ) : (
                  <Slots capacity={capacity} count={count} />
                ))}
            </div>
          );
        })}
      </div>
    );
  }
  function mini(p: BattlePlayer) {
    const a = city(p),
      b = land(p),
      cols = Math.max(6, a.length, b.length);
    return (
      <div className="mini" style={vars({ "--cols": cols })}>
        {range(cols * 2).map((j) => {
          const tile = j < cols ? a[j] : b[j - cols];
          return tile ? (
            <i
              key={j}
              className="art"
              {...(j < cols
                ? { style: picture(building(tile.kind)), title: catalog.get(tile.kind)?.name }
                : field(tile.kind))}
            />
          ) : (
            <i key={j} />
          );
        })}
      </div>
    );
  }
  const bots = (game.last_actions ?? [])
    .filter((a) => a != null && !human(a.actor))
    .sort((a, b) => (b?.sequence ?? 0) - (a?.sequence ?? 0));
  const latest = bots[0];
  const detail = players.find((p) => popup === "player" + p.seat);
  const extras = actions.filter(
    (a) =>
      !a.target ||
      ["pass", "use_hacienda", "use_hospice", "produce", "wharf", "use_university", "quarry"].includes(
        a.target.key,
      ),
  );
  const choices = (items: NamedAction[]) =>
    items.map((a) => (
      <button key={a.action_id} {...bind(a)}>
        {a.label}
      </button>
    ));
  const roleIndex = Number(panel.split(":")[1]);
  const roleList = Object.keys(roles);
  const roleName = (r: string) => (r === "settler" ? "开拓者" : roles[r]);
  const winner = v.ranking_groups?.[0]?.map((s) => names[s]).join("、");
  const label = v.game_over
    ? "胜者 " + winner
    : actor == null
      ? "等待"
      : names[actor] + " · " + (roleName(v.current_role ?? "") ?? "选职业");
  return (
    <div className="desk">
      <header>
        <h1>✦ 波多黎各</h1>
        <b>第 {v.round} 轮</b>
        <span className="turn" title={names[v.governor]}>
          总督 {names[v.governor]}
        </span>
        <button onClick={() => show("supply")}>公共 VP {v.vp_supply} · 库存</button>
        <span className="push turn" aria-live="polite" title={props.status}>
          {props.status}
        </span>
        {game.mode === "H3_A1" && !game.bot_pending && (
          <select
            aria-label="录入来源"
            value={props.submitter}
            onChange={(e) => props.setSubmitter(e.target.value as Props["submitter"])}
          >
            <option value="REFEREE">裁判代录</option>
            <option value="HUMAN">本人录入</option>
          </select>
        )}
        <select
          aria-label="AI动作间隔"
          value={props.speed}
          onChange={(e) => props.changeSpeed(Number(e.target.value))}
        >
          {PLAYBACK_SPEEDS.map((s) => (
            <option key={s} value={s}>
              {s} 秒
            </option>
          ))}
        </select>
        <button disabled={v.game_over || (!props.playback && disabled)} onClick={props.togglePlayback}>
          {props.playback ? "暂停播放" : "自动播放"}
        </button>
        <button disabled={disabled || !game.bot_pending || v.game_over} onClick={props.step}>
          单步
        </button>
        <button onClick={props.classic} title="裁判暂停、修正、批注、导出、恢复与新开局">
          完整面板
        </button>
        <button disabled={disabled} onClick={props.exit}>
          保存退出
        </button>
      </header>
      <main>
        <aside>
          {players
            .filter((p) => p !== me)
            .map((p) => (
              <button
                key={p.seat}
                className={"player paper" + (actor === p.seat ? " active-seat" : "")}
                style={{ gridTemplateRows: "auto 1fr auto" }}
                onClick={() => show("player" + p.seat)}
              >
                <div className="row">
                  {badge(p.seat)}
                  <small>{human(p.seat) ? "真人" : "AI"}</small>
                  {stats(p)} ›
                </div>
                {mini(p)}
                {stock(p)}
              </button>
            ))}
          <button className="log" onClick={() => show("log")}>
            <h2>
              AI 行动记录 <small className="push">查看 ›</small>
            </h2>
            <span aria-live="polite">
              {latest ? names[latest.actor] + " · " + latest.label : "暂无已完成的 AI 行动"}
            </span>
            <small>
              {game.last_completed_action?.source === "MODEL"
                ? (props.presentation.at(-1) ?? "查看公开行动与结果")
                : "查看公开行动与结果"}
            </small>
          </button>
        </aside>
        <article className={mayor ? "allocating" : undefined}>
          <div className="row">
            {badge(me.seat)}
            <h2>{game.mode === "H1_A3" ? "我的版图" : "真人版图"}</h2>
            {stats(me)}
            <button className="action" onClick={() => show("player" + me.seat)}>
              明细 ›
            </button>
          </div>
          {stock(me, true)}
          {mayor && <AllocationBar draft={mayor} received={props.allocation!.received} />}
          <div className="area">
            <h2>
              城市 <small>{city(me).length} / 12</small>
              <button className={"action push" + (shopTurn ? " live" : "")} onClick={() => show("shop")}>
                购买建筑 ›
              </button>
            </h2>
            {board(me, true, true)}
          </div>
          <div className="area">
            <h2>
              岛屿 <small>{land(me).length} / 12</small>
              <small className="push">圣胡安待命 {mayor?.idle ?? me.san_juan_colonists} ｜</small>
              <i className="disc" />
              <small>上工</small>
              <i className="hole" />
              <small>空位</small>
            </h2>
            {board(me, false, true)}
          </div>
        </article>
        <section>
          <div className="panel sea">
            <h2>
              货运港 <small className="push">已装 / 船容</small>
            </h2>
            {v.cargo_ships.map((s) => (
              <button key={s.ship_id} {...bind(at("shipping", String(s.ship_id)), "ship")}>
                <div className="dock">
                  <div
                    className={
                      "hold " + (s.capacity % 2 ? "odd" : "even") + (s.capacity === 7 ? " seven" : "")
                    }
                  >
                    <Hull id={s.ship_id} />
                    {range(s.capacity).map((i) => (
                      <div key={i} className="slot">
                        {s.good && i < s.load && <Gem kind={s.good} />}
                      </div>
                    ))}
                  </div>
                </div>
                <small>
                  {s.good ? goods[s.good] : "空船"}　{s.load} / {s.capacity}
                </small>
              </button>
            ))}
          </div>
          <div className="pair">
            <button className="panel" onClick={() => show("trade")}>
              <h2>
                交易厅 <small>{v.trading_house.length} / 4</small>
              </h2>
              <div className="row tray trade">
                {range(4).map((i) => (
                  <div className="slot" key={i}>
                    {v.trading_house[i] && <Gem kind={v.trading_house[i]} />}
                  </div>
                ))}
              </div>
            </button>
            <div className="panel">
              <h2>
                工人等候区{" "}
                <small>
                  {v.colonist_ship} 人 · 剩余 {v.colonist_supply}
                </small>
              </h2>
              <div className="row tray waiting">
                {range(v.colonist_ship).map((i) => (
                  <i className="disc" key={i} />
                ))}
              </div>
            </div>
          </div>
          <div className="panel">
            <h2>
              开拓区 <small>明置 / 累计翻出</small>
              <button className="push sub" onClick={() => show("land")}>
                采石场 {v.quarry_supply}　统计 ›
              </button>
            </h2>
            <div className="lands">
              <button className="stack" onClick={() => show("land")}>
                牌堆
                <br />
                {v.draw_count ?? "—"}
              </button>
              {range(5).map((i) => {
                const g = v.visible_plantations[i];
                return g ? (
                  <button key={i} {...bind(at("plantations", String(i)), "tile", () => show("land"))}>
                    <div className="art" {...field(g)} />
                    <div className="label">{goods[g]}</div>
                  </button>
                ) : (
                  <div className="empty" key={i} />
                );
              })}
            </div>
            <div className="stock">
              {crops.map((g) => (
                <small key={g}>
                  {goods[g]} {v.visible_plantations.filter((x) => x === g).length}/
                  {v.market_reveals?.[g] ?? 0}
                </small>
              ))}
            </div>
          </div>
        </section>
      </main>
      <footer>
        <h2>
          <span title={label}>{label}</span>
          {editor && (
            <button className="primary" onClick={props.edit}>
              {editor}
            </button>
          )}
          {v.game_over ? (
            <button className="primary" onClick={() => show("results")}>
              最终得分
            </button>
          ) : (
            !game.bot_pending &&
            !editor &&
            !mayor && (
              <>
                <small>{actions.length} 项可选</small>
                {choices(extras)}
                {actions.length > 0 && (
                  <button className="primary" onClick={() => show("actions")}>
                    全部行动 ›
                  </button>
                )}
              </>
            )
          )}
          {mayor ? (
            <>
              {mayor.draft.error ? (
                <span role="alert" className="draft-error" title={mayor.draft.error}>
                  {mayor.draft.error}
                </span>
              ) : (
                <span className="draft-hint">
                  点击空圈放上工人，点击紫片取下工人。
                  {mayor.remaining ? "全部分配后再确认。" : "分配完成，可继续调整或确认。"}
                </span>
              )}
              <small className="push">{mayor.draft.restored ? "已恢复本机草稿" : "确认前仅保存草稿"}</small>
            </>
          ) : (
            <small className="push">
              {game.bot_pending
                ? props.playback
                  ? "AI 行动中"
                  : "播放已暂停"
                : v.game_over
                  ? "对局结束"
                  : "金框可直接落子"}
            </small>
          )}
        </h2>
        <div className="rack">
          {roleList.map((r, i) => {
            const owner = players.find((p) => p.selected_role === r);
            const bonus = v.role_doubloon_bonuses[r];
            return (
              <button
                key={r}
                {...bind(at("roles", r), "role" + (v.role_availability[r] ? "" : " taken"), () =>
                  show("role:" + i),
                )}
              >
                <div
                  className={"portrait art" + (i > 3 ? " extra" : "")}
                  style={picture(i > 3 ? i - 4 : i + 12)}
                />
                <b title={specialties[i]}>
                  {roleName(r)}
                  <small>{owner ? names[owner.seat] : descriptions[i]}</small>
                </b>
                {bonus > 0 && <i className="coin">+{bonus}</i>}
              </button>
            );
          })}
        </div>
      </footer>
      {detail && (
        <Modal title={names[detail.seat] + " · 初始顺位 " + (order(detail.seat) + 1)} close={close}>
          <p>
            金币 {detail.doubloons}　{detail === me ? "筹码" : "公开累计筹码"} {chips(detail) ?? "—"}　建筑{" "}
            {buildingPoints(detail)}　{v.game_over ? "终局" : "当前"}得分 {score(detail)}　待命{" "}
            {detail === me && mayor ? mayor.idle : detail.san_juan_colonists}
          </p>
          {detail !== me && !v.game_over && (
            <small>按公开得分事件与建筑面分合计，不含终局加分或裁判直接改分。</small>
          )}
          {detail === me && mayor && <p>显示当前配工草稿，关闭明细后可在版图上调整。</p>}
          {stock(detail)}
          <h3>城市</h3>
          {board(detail, true)}
          <h3>岛屿</h3>
          {board(detail, false)}
        </Modal>
      )}
      {panel === "shop" && (
        <Modal title={"建筑市场 · " + names[me.seat] + " 持有 " + me.doubloons + " 金"} close={close}>
          <small>标注原价。金框可直接购买，折扣由游戏结算。</small>
          <div className="choices">{choices(extras)}</div>
          <div className="shop">
            {v.building_supply
              .slice()
              .sort((a, b) => Number(!!at("buildings", b.kind)) - Number(!!at("buildings", a.kind)))
              .map((b) => (
                <button key={b.kind} {...bind(at("buildings", b.kind))}>
                  <b>{b.name}</b> × {b.count}
                  <br />
                  <small>
                    {b.cost} 金 · {b.vp} 分 · {b.capacity} 工位 · {b.city_spaces ?? 1} 格
                  </small>
                </button>
              ))}
          </div>
        </Modal>
      )}
      {panel === "actions" && (
        <Modal title={label} close={close}>
          <div className="choices">{choices(actions)}</div>
        </Modal>
      )}
      {panel === "land" && (
        <Modal title="开拓记录" close={close}>
          <p>
            牌堆 {v.draw_count} 张 · 弃牌 {v.discard_count} 张 · 采石场 {v.quarry_supply} 块
          </p>
          <p>累计只统计公开市场翻牌，含首次明置和重新洗牌后的翻出，不计起始分配、农庄盲抽或裁判直接改动。</p>
          {crops.map((g) => (
            <p key={g}>
              <Gem kind={g} /> {goods[g]}　当前 {v.visible_plantations.filter((x) => x === g).length}　累计{" "}
              {v.market_reveals?.[g] ?? 0}
            </p>
          ))}
          <div className="choices">{choices(actions.filter((a) => a.target?.area === "plantations"))}</div>
        </Modal>
      )}
      {panel === "trade" && (
        <Modal title="交易厅" close={close}>
          <p>{v.trading_house.map((g) => goods[g]).join("、") || "暂无货物"}</p>
          <div className="choices">{choices(actions.filter((a) => a.target?.area === "trade"))}</div>
          {game.last_trading_action &&
            actionPresentation(game.last_trading_action, names, v).map((x, i) => <p key={i}>{x}</p>)}
        </Modal>
      )}
      {panel === "supply" && (
        <Modal title="公共库存" close={close}>
          {crops.map((g) => (
            <p key={g}>
              <Gem kind={g} /> {goods[g]}　{v.goods_supply[g]}
            </p>
          ))}
          <p>
            筹码 {v.vp_supply}　工人 {v.colonist_supply}　采石场 {v.quarry_supply}
          </p>
        </Modal>
      )}
      {panel === "log" && (
        <Modal title="每位 AI 最近一次完整行动" close={close}>
          {!latest && <p>暂无完成的行动</p>}
          {bots.map(
            (a) =>
              a && (
                <div key={a.actor}>
                  <h3>
                    {names[a.actor]} · 第 {a.round} 轮 · {a.label}
                  </h3>
                  {actionPresentation(a, names, v).map((x, i) => (
                    <p key={i}>{x}</p>
                  ))}
                </div>
              ),
          )}
          <button className="action" onClick={props.classic}>
            完整面板 · 公开事件与批注
          </button>
        </Modal>
      )}
      {panel.startsWith("role:") && (
        <Modal title={roleName(roleList[roleIndex])} close={close}>
          <p>{specialties[roleIndex]}</p>
        </Modal>
      )}
      {panel === "results" && (
        <Modal title="最终得分" close={close}>
          {v.ranking_groups?.map((group, i) => (
            <p key={i}>
              第 {1 + (v.ranking_groups?.slice(0, i).flat().length ?? 0)} 名　
              {group.map((s) => names[s] + " " + v.final_scores?.[String(s)] + " 分").join("、")}
            </p>
          ))}
          <p>
            {game.match_report === "saved"
              ? "已保存终局战报"
              : game.match_report === "failed"
                ? "战报生成失败，请在完整面板刷新重试"
                : ""}
          </p>
          <button className="action" onClick={props.classic}>
            完整面板 · 导出记录
          </button>
        </Modal>
      )}
    </div>
  );
}
