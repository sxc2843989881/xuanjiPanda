"""逐年真实自然年收益对比：策略 vs 成长100 vs 价值100（均以前一年最后交易日收盘为基准）。"""
import os
import sys

sys.path.insert(0, r'c:\XuanJLH\pandaai\panda_quantflow\src')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd

from signal_generator_dct import load_index_data

D = os.path.dirname(os.path.abspath(__file__))
nav = pd.read_csv(os.path.join(D, 'results', 'b4v10_nav.csv'),
                  encoding='utf-8-sig', parse_dates=['date'])
nav = nav.set_index('date')['total_profit']
g, v = load_index_data()
g.index = pd.to_datetime(g.index)
v.index = pd.to_datetime(v.index)

common = nav.index.intersection(g.index).intersection(v.index)
nav, g, v = nav.reindex(common), g.reindex(common), v.reindex(common)

print('%-6s %10s %10s %10s %12s' % ('年份', '策略', '成长100', '价值100', '相对最优腿'))
print('-' * 56)
for y in range(2013, 2027):
    idx = nav.index[nav.index.year == y]
    if len(idx) < 2:
        continue
    prev = nav.index[nav.index < idx[0]]
    if len(prev) == 0:
        continue
    b = prev[-1]
    rs = nav.loc[idx[-1]] / nav.loc[b] - 1
    rg = g.loc[idx[-1]] / g.loc[b] - 1
    rv = v.loc[idx[-1]] / v.loc[b] - 1
    best = max(rg, rv)
    flag = '  <<< 跑输两腿' if rs < min(rg, rv) else ''
    print('%d %9.2f%% %9.2f%% %9.2f%% %11.2f%%%s'
          % (y, rs * 100, rg * 100, rv * 100, (rs - best) * 100, flag))

# 2016 月度对比
print('\n2016 月度收益对比')
print('%-8s %10s %10s %10s' % ('月份', '策略', '成长100', '价值100'))
sub = nav[nav.index.year == 2016]
for m in range(1, 13):
    idx = sub.index[sub.index.month == m]
    if len(idx) == 0:
        continue
    prev = nav.index[nav.index < idx[0]][-1]
    print('%-8d %9.2f%% %9.2f%% %9.2f%%'
          % (m, (nav.loc[idx[-1]] / nav.loc[prev] - 1) * 100,
             (g.loc[idx[-1]] / g.loc[prev] - 1) * 100,
             (v.loc[idx[-1]] / v.loc[prev] - 1) * 100))
