"""2016 深度诊断：B4V9 vs B4V10 对比、换向质量、T值震荡度。"""
import os
import sys

sys.path.insert(0, r'c:\XuanJLH\pandaai\panda_quantflow\src')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import pandas as pd
import pymongo

from signal_generator_dct import load_index_data

D = os.path.dirname(os.path.abspath(__file__))
BT9 = '6afa54ee5b908502badbc03d'
BT10 = '6afa5769fb674d954301981a'

client = pymongo.MongoClient('mongodb://panda:panda@127.0.0.1:27018/admin',
                             serverSelectionTimeoutMS=5000)
db = client['panda']


def load_nav(bt):
    acc = pd.DataFrame(list(db['panda_backtest_account'].find(
        {'back_id': bt, 'type': 0}, {'_id': 0, 'gmt_create': 1, 'total_profit': 1})))
    acc['date'] = pd.to_datetime(acc['gmt_create'])
    acc = acc.sort_values('date').drop_duplicates('date')
    return acc.set_index('date')['total_profit'] / 10000.0


def load_pos(bt):
    pos = pd.DataFrame(list(db['panda_backtest_position'].find(
        {'back_id': bt}, {'_id': 0, 'gmt_create': 1, 'contract_code': 1, 'position': 1})))
    pos['date'] = pd.to_datetime(pos['gmt_create'])
    pos = pos[pos['position'] != 0]
    return {d: ('G' if '480080.SZ' in set(g['contract_code']) else
                ('V' if '480081.SZ' in set(g['contract_code']) else 'C'))
            for d, g in pos.groupby('date')}


nav9, nav10 = load_nav(BT9), load_nav(BT10)
pos9, pos10 = load_pos(BT9), load_pos(BT10)
client.close()
g, v = load_index_data()
g.index = pd.to_datetime(g.index)
v.index = pd.to_datetime(v.index)


def state_series(pos, nav):
    return pd.Series({d: pos.get(d, 'C') for d in nav.index}).sort_index()


st9, st10 = state_series(pos9, nav9), state_series(pos10, nav10)


def year_ret(nav, y):
    idx = nav.index[nav.index.year == y]
    b = nav.index[nav.index < idx[0]][-1]
    return nav.loc[idx[-1]] / nav.loc[b] - 1


print('=' * 66)
print('2016 真实自然年收益（以前一年末收盘为基准）')
print('  B4V9 固定DC=5 : %+.2f%%' % (year_ret(nav9, 2016) * 100))
print('  B4V10 HAD     : %+.2f%%' % (year_ret(nav10, 2016) * 100))
print('  成长100       : %+.2f%%' % ((g.loc['2016-12-30'] / g.loc['2015-12-31'] - 1) * 100))
print('  价值100       : %+.2f%%' % ((v.loc['2016-12-30'] / v.loc['2015-12-31'] - 1) * 100))


def switches(st, y=None):
    out = []
    prev = None
    for d, s in st.items():
        if y is not None and d.year != y:
            prev = s
            continue
        if prev is not None and s != prev:
            out.append((d, prev, s))
        prev = s
    return out


sw10 = switches(st10, 2016)
sw9 = switches(st9, 2016)
s16 = st10[st10.index.year == 2016]
print('\n2016 换仓次数: B4V9=%d 次  B4V10=%d 次' % (len(sw9), len(sw10)))
print('2016 持仓天数: G=%d V=%d C=%d  (共%d天)'
      % ((s16 == 'G').sum(), (s16 == 'V').sum(), (s16 == 'C').sum(), len(s16)))
print('2016 平均持有段长度: %.1f 天' % (len(s16) / (len(sw10) + 1)))


def leg_ret(sym, a, b):
    s = g if sym == 'G' else v
    return s.loc[b] / s.loc[a] - 1


def eval_switch(d, old, new, horizon=10):
    idx = g.index
    i = idx.get_loc(d)
    j = min(i + horizon, len(idx) - 1)
    a, b = idx[i], idx[j]
    r_old = 0.0 if old == 'C' else leg_ret(old, a, b)
    r_new = 0.0 if new == 'C' else leg_ret(new, a, b)
    return r_new - r_old


print('\n' + '=' * 66)
print('换向质量：换向后 10 日「新腿 − 旧腿」收益差（空仓计 0）')
print('=' * 66)
r10 = np.array([eval_switch(d, o, n) for (d, o, n) in sw10])
r9 = np.array([eval_switch(d, o, n) for (d, o, n) in sw9])
print('  B4V10 2016: %d次, 均值=%+.2f%%, 胜率=%.1f%%' % (len(r10), r10.mean() * 100, (r10 > 0).mean() * 100))
print('  B4V9  2016: %d次, 均值=%+.2f%%, 胜率=%.1f%%' % (len(r9), r9.mean() * 100, (r9 > 0).mean() * 100))
allsw = switches(st10)
ra = np.array([eval_switch(d, o, n) for (d, o, n) in allsw])
print('  B4V10 全期: %d次, 均值=%+.2f%%, 胜率=%.1f%%' % (len(ra), ra.mean() * 100, (ra > 0).mean() * 100))

# 2016 最差5次换向
print('\n2016 最差 5 次换向（按换向后10日相对收益）')
pair = sorted(zip(r10, sw10))[:5]
for r, (d, o, n) in pair:
    print('  %s  %s→%s  10日相对 %+.2f%%'
          % (d.date(), {'G': '成长', 'V': '价值', 'C': '空仓'}[o],
             {'G': '成长', 'V': '价值', 'C': '空仓'}[n], r * 100))

# T值震荡度
ratio = g / v
dev = ratio / ratio.rolling(20).mean() - 1
t = dev / dev.rolling(20).std()
sign = np.sign(t)
flip = (sign != sign.shift(1)) & sign.notna() & sign.shift(1).notna() & (sign != 0) & (sign.shift(1) != 0)
flips_all = flip[flip].index
print('\n' + '=' * 66)
print('T值震荡度（|T|均值越低、翻转越多 = 越震荡）')
print('  %-6s %8s %8s %18s' % ('年份', '|T|均值', '翻转次数', 'T区间'))
for y in range(2013, 2027):
    ty = t[t.index.year == y].dropna()
    if len(ty) == 0:
        continue
    print('  %-6d %8.2f %8d   [%6.2f, %6.2f]'
          % (y, ty.abs().mean(), len(flips_all[flips_all.year == y]), ty.min(), ty.max()))
