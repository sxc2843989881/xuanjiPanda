"""诊断 2016 年策略跑输两腿的原因：净值 vs 指数、实际持仓段收益拆解、换向记录。"""
import os
import sys

sys.path.insert(0, r'c:\XuanJLH\pandaai\panda_quantflow\src')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import pandas as pd
import pymongo

from signal_generator_dct import load_index_data

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, 'results')
BT = '6afa5769fb674d954301981a'

nav = pd.read_csv(os.path.join(OUT, 'b4v10_nav.csv'), encoding='utf-8-sig', parse_dates=['date'])
nav = nav.set_index('date')['total_profit']

client = pymongo.MongoClient('mongodb://panda:panda@127.0.0.1:27018/admin',
                             serverSelectionTimeoutMS=5000)
db = client['panda']
pos = pd.DataFrame(list(db['panda_backtest_position'].find(
    {'back_id': BT}, {'_id': 0, 'gmt_create': 1, 'contract_code': 1, 'position': 1})))
client.close()
pos['date'] = pd.to_datetime(pos['gmt_create'])
pos = pos[pos['position'] != 0]

g, v = load_index_data()
g.index = pd.to_datetime(g.index)
v.index = pd.to_datetime(v.index)

y = 2016
seg_nav = nav[nav.index.year == y]
d0, d1 = seg_nav.index[0], seg_nav.index[-1]
base = nav.index[nav.index < d0][-1]

print('=' * 74)
print('2016 区间: %s(前收基准 %s) ~ %s' % (d0.date(), base.date(), d1.date()))
print('  策略净值: %+.2f%%' % ((seg_nav.iloc[-1] / nav.loc[base] - 1) * 100))
print('  成长100 : %+.2f%%' % ((g.loc[d1] / g.loc[base] - 1) * 100))
print('  价值100 : %+.2f%%' % ((v.loc[d1] / v.loc[base] - 1) * 100))
print('  50/50   : %+.2f%%' % (((g.loc[d1] / g.loc[base] - 1) + (v.loc[d1] / v.loc[base] - 1)) / 2 * 100))

# 实际持仓状态
held = {}
for d, grp in pos.groupby('date'):
    codes = set(grp['contract_code'].unique())
    held[d] = 'G' if '480080.SZ' in codes else ('V' if '480081.SZ' in codes else 'C')
state = pd.Series({d: held.get(d, 'C') for d in seg_nav.index})

print('\n2016 持仓天数: 成长%d 天 / 价值%d 天 / 空仓%d 天'
      % ((state == 'G').sum(), (state == 'V').sum(), (state == 'C').sum()))

# 换向记录（基于实际持仓）
print('\n' + '=' * 74)
print('2016 实际换仓记录')
print('=' * 74)
prev = state.iloc[0]
print('  %s  起点持仓 %s' % (d0.date(), {'G': '成长', 'V': '价值', 'C': '空仓'}[prev]))
for d in state.index[1:]:
    if state.loc[d] != prev:
        print('  %s  %s → %s' % (d.date(), {'G': '成长', 'V': '价值', 'C': '空仓'}[prev],
                                  {'G': '成长', 'V': '价值', 'C': '空仓'}[state.loc[d]]))
        prev = state.loc[d]

# 持仓段拆解
print('\n' + '=' * 74)
print('2016 各持仓段收益拆解（段收益以段前一交易日收盘为基准）')
print('=' * 74)
segs = []
s = state.index[0]
for d in state.index[1:]:
    if state.loc[d] != state.loc[s]:
        segs.append((s, state.index[state.index.get_loc(d) - 1], state.loc[s]))
        s = d
segs.append((s, state.index[-1], state.loc[s]))

tot_cost = 0.0
for (a, b, st) in segs:
    pre = nav.index[nav.index < a][-1]
    rp = nav.loc[b] / nav.loc[pre] - 1
    rg = g.loc[b] / g.loc[pre] - 1
    rv = v.loc[b] / v.loc[pre] - 1
    n = len(nav.loc[a:b])
    print('  %s~%s %s %3d天  策略%+7.2f%%  成长%+7.2f%%  价值%+7.2f%%  相对最优%+7.2f%%'
          % (a.date(), b.date(), {'G': '成长', 'V': '价值', 'C': '空仓'}[st], n,
             rp * 100, rg * 100, rv * 100,
             (rp - max(rg, rv)) * 100))

# 空仓期机会成本
print('\n' + '=' * 74)
print('空仓段机会成本')
print('=' * 74)
for (a, b, st) in segs:
    if st != 'C':
        continue
    pre = nav.index[nav.index < a][-1]
    rg = g.loc[b] / g.loc[pre] - 1
    rv = v.loc[b] / v.loc[pre] - 1
    print('  %s~%s %3d天  成长%+7.2f%%  价值%+7.2f%%' % (a.date(), b.date(), len(nav.loc[a:b]), rg * 100, rv * 100))
