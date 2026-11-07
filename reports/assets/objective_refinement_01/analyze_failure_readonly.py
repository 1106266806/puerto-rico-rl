"""Recalculate descriptive evidence from sealed JSON; never load a policy or step a game."""

import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path('D:/PuertoRicoArtifacts/EXPERT_POOL_OBJECTIVE_REFINEMENT_01')
OUT = Path(__file__).parent


def read(path):
    return json.loads(path.read_bytes())


def main():
    reviewed = read(OUT / 'reviewed_results.json')
    checked = {}
    for rel, expected in reviewed['source_sha256'].items():
        actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        assert actual == expected, rel
        checked[rel] = actual
    diag = read(ROOT / 'analysis/diagnostics.json')
    close = read(ROOT / 'analysis/closeout.json')
    expected_receipts = {s['path']: s['sha256'] for s in diag['sources']}
    result = dict(source_sha256=checked, new_games=0, new_updates=0, groups={},
                  limitations=['Training windows use completion update, not frozen-policy curves.',
                               'Gradient projection diagnostic excludes entropy, Adam and clipping.',
                               'Economic differences are descriptive, not intervention effects.'])
    for arm in 'ABC':
        windows = defaultdict(Counter)
        opportunities = Counter()
        terminals = Counter()
        semantic = 0
        for seed in range(3):
            for update in range(1, 129):
                rel = f'train/{arm}/s{seed}/receipts/{update:04}.json'
                raw = (ROOT / rel).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == expected_receipts[rel], rel
                receipt = json.loads(raw)
                assert receipt['update'] == update and receipt['seed'] == seed
                metrics = receipt['metrics']
                semantic += metrics['semantic_commits']
                for game in metrics['games']:
                    seat = game['spec']['seat']
                    groups = game['ranking_groups']
                    index = next(i for i, g in enumerate(groups) if seat in g)
                    rank_reward = 1.0 if len(groups) <= 1 else 1 - 2 * index / (len(groups)-1)
                    table = game['spec']['table']
                    period = 'first32' if update <= 32 else 'last32' if update >= 97 else 'middle64'
                    for key in [('all128', table), (period, table)]:
                        w = windows[key]
                        w['games'] += 1
                        w['floor'] += rank_reward == -1
                        w['rank_reward_sum'] += rank_reward
                        w['objective_reward_sum'] += game['training_reward']
                    terminals['games'] += 1
                    terminals['rank_reward_sum'] += rank_reward
                    terminals['floor'] += rank_reward == -1
                    for row in game['economy_diagnostic']['first_six_rounds']:
                        opportunities.update(row['opportunities'])
        cats = close['decision_categories'][arm]
        total = sum(x['rows'] for x in cats.values())
        nonforced = sum(x['rows'] for k, x in cats.items() if k.endswith('/nonforced'))
        assert total == 3 * 128 * 2048
        assert sum(x['optimization_rows'] for x in cats.values()) == total * 4
        gradients = [x for updates in close['gradients'][arm].values() for x in updates.values()]
        ratios = [x['weighted_value_norm']/x['actor_norm'] for x in gradients]
        curves = {}
        for name, lo, hi in [('first32', 1, 32), ('last32', 97, 128)]:
            rows = [r for s in range(3) for r in diag['curves'][f'{arm}_s{s}'] if lo <= r['update'] <= hi]
            curves[name] = {k: statistics.mean(x[k] for x in rows)
                            for k in ('entropy', 'approx_kl', 'clip_fraction', 'value_loss',
                                      'gradient_before_clip', 'gradient_after_clip')}
        result['groups'][arm] = dict(
            completed_games=terminals['games'], semantic_commits=semantic,
            nonforced_fraction=nonforced/total,
            decision_categories={k: dict(v, share_all=v['rows']/total,
                                        share_nonforced=v['rows']/nonforced if k.endswith('/nonforced') else None)
                                 for k, v in cats.items()},
            gradients=dict(count=len(gradients), negative_cosine=sum(x['cosine']<0 for x in gradients),
                           value_larger=sum(r>1 for r in ratios), median_value_actor_ratio=statistics.median(ratios),
                           negative_actor_dot_combined=sum(x['actor_norm']**2+x['dot']<0 for x in gradients)),
            windows={f'{period}/{table}': dict(v, floor_fraction=v['floor']/v['games'],
                       rank_reward_mean=v['rank_reward_sum']/v['games']) for (period, table),v in windows.items()},
            first6_opportunities=dict(opportunities), curves=curves)
    result['economy_d2'] = {}
    for label, ids in [('P',[f'P{i}' for i in range(3)])] + [(g,[f'{g}_s{i}' for i in range(3)]) for g in 'ABC'] + [('E6',['E6']),('Strategic',['Strategic'])]:
        rows = [diag['economy'][f'{model}/D2'] for model in ids]
        assert all(r['games'] == 128 for r in rows)
        roles = Counter()
        for r in rows:
            roles.update(r['roles'])
        result['economy_d2'][label] = dict(
            games=128*len(ids),
            economy={k: statistics.mean(x['economy'][k] for x in rows) for k in rows[0]['economy']},
            roles=dict(roles), role_shares={k:v/sum(roles.values()) for k,v in roles.items()})
    result['checked_training_receipts'] = 1152
    result['completed_training_games'] = sum(g['completed_games'] for g in result['groups'].values())
    result['formal_results'] = reviewed['summary']
    result['lambda_terminal_residual_weights'] = {str(n):0.95**n for n in (20,50,100)}
    (OUT / 'failure_analysis.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('PASS', result['checked_training_receipts'], 'receipt hashes;', result['completed_training_games'], 'completed games; no new games/updates')
    for arm, g in result['groups'].items():
        print(arm, 'gradients', g['gradients'])
        for key,v in g['windows'].items():
            if key.startswith(('all128/strong','all128/mixed_e','first32/strong','last32/strong','first32/mixed_e','last32/mixed_e')):
                print(key, v['games'], 'floor%',round(v['floor_fraction']*100,2),'rank reward',round(v['rank_reward_mean'],4))
        o=g['first6_opportunities']
        print('first6 opportunities', {k:o.get(k,0) for k in ('sale_offer','sale_taken','positive_cash_offer','positive_cash_pass','build_offer','build_taken')})


if __name__ == '__main__':
    main()
