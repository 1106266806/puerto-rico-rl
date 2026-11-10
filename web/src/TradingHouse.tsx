import { goods } from "./battleTypes";
import { CropIcon } from "./BattleIcons";

export default function TradingHouse({ contents, compact = false, summary, highlightIndex, highlightToken }: { contents: string[]; compact?: boolean; summary?: string; highlightIndex?: number; highlightToken?: string }) {
  const occupied = contents.length;
  return <section className={"battle-trading-house" + (compact ? " is-compact" : "")} aria-label={compact ? "商人行动交易厅" : "公共交易厅"}>
    <div className="battle-trading-heading"><h2>交易厅</h2><strong>占用 {occupied}/4 · 剩余 {Math.max(0, 4 - occupied)}</strong></div>
    <ol className="battle-trading-slots" aria-label="交易厅四个货位">
      {[0, 1, 2, 3].map(index => <li key={index === highlightIndex ? index + "-" + highlightToken : index} className={(contents[index] ? "is-occupied commodity-" + contents[index] : "is-empty") + (index === highlightIndex && contents[index] ? " is-new-sale" : "")} aria-label={"货位" + (index + 1) + "：" + (contents[index] ? goods[contents[index]] ?? contents[index] : "空位")}>
        <span className="battle-slot-index">{index + 1}</span>
        {contents[index] && <CropIcon kind={contents[index]} />}
        <b>{contents[index] ? goods[contents[index]] ?? contents[index] : "空位"}</b>
      </li>)}
    </ol>
    {summary && <p className="battle-trading-summary" aria-live="polite">{summary}</p>}
  </section>;
}
