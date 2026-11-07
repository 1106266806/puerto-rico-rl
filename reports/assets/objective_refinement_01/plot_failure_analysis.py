"""Static research figure from the checked descriptive analysis, no model execution."""

import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt


root = Path(__file__).parent
data = json.loads((root / 'failure_analysis.json').read_text(encoding='utf-8'))
plt.rcParams.update({'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'DejaVu Sans'],
                     'axes.unicode_minus': False, 'font.size': 11})
fig, axes = plt.subplots(1, 2, figsize=(13.6, 4.9), gridspec_kw={'width_ratios': [1, 1.35]})
colors = ['#4c78a8', '#1b8568', '#d9812b']
for i, arm in enumerate('ABC'):
    row = data['formal_results']['practical'][arm]
    axes[0].errorbar(row['mean'], 2-i, xerr=[[row['mean']-row['interval'][0]], [row['interval'][1]-row['mean']]],
                     fmt='o', color=colors[i], capsize=6, linewidth=2, markersize=8)
    axes[0].text(row['mean'], 2-i+0.18, f"{row['mean']:+.3f}", ha='center')
axes[0].axvline(0, color='#333333', linewidth=1)
axes[0].axvline(.1, color='#777777', linestyle='--', linewidth=1)
axes[0].set_yticks([2,1,0], ['A 原奖励 γ=.99', 'B 原奖励 γ=1', 'C 增加终局分差'])
axes[0].set_ylim(-.5,2.6)
axes[0].set_xlim(-.27,.21)
axes[0].set_title('相对旧P：没有可确认的综合提升', pad=16, weight='bold')
axes[0].set_xlabel('综合名次改善（正数更好）\n98.33%校正区间；虚线为+0.10门槛')
axes[0].grid(axis='x', alpha=.2)
labels = ['旧P','A','B','C','E6','Strategic']
keys = ['P','A','B','C','E6','Strategic']
bottom = [0.0]*6
for key, label, color in [('vp','VP筹码','#4c78a8'), ('building_points','建筑分','#1b8568'), ('large_bonus','大建筑额外分','#d9812b')]:
    values = [data['economy_d2'][k]['economy'][key] for k in keys]
    axes[1].bar(labels,values,bottom=bottom,label=label,color=color,width=.65)
    bottom = [a+b for a,b in zip(bottom,values)]
for i,total in enumerate(bottom):
    axes[1].text(i,total+.7,f'{total:.1f}',ha='center')
axes[1].set_ylim(0,55)
axes[1].set_ylabel('每局平均终局分')
axes[1].set_title('D2留出专家桌：发展与得分链条仍落后', pad=16, weight='bold')
axes[1].legend(frameon=False,loc='upper left',ncols=3,fontsize=9)
axes[1].grid(axis='y',alpha=.2)
axes[1].set_axisbelow(True)
for ax in axes:
    ax.spines[['top','right']].set_visible(False)
fig.text(.5,.015,'同一轮H_role评测；A/B/C及旧P为三父路径均值，E6与Strategic各为单策略。经济差异不是因果效应。',ha='center',fontsize=10,color='#444444')
fig.tight_layout(rect=(0,.06,1,1))
fig.savefig(root/'failure_analysis.png',dpi=170,facecolor='white')
print(root/'failure_analysis.png')
