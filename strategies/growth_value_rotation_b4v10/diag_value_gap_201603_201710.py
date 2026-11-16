"""归因 2016-03 至 2017-10 B4V10 相对价值100的收益差距。"""
import os
import sys

import numpy as np
import pandas as pd
import pymongo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from signal_generator_dct import load_index_data

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, 'results')
BT = '6afa5769fb674d954301981a'
START, END = pd.Timestamp('2016-03-01'), pd.Timestamp('2017-10-31')

nav = pd.read_csv(os.path.join(OUT, 'b4v10_nav.csv'), encoding='utf-8-sig', parse_dates=['date'])
nav = nav.set_index('date')['total_profit'].sort_index()
g, v = load_index_data()
g.index = pd.to_datetime(g.index)
v.index = pd.to_datetime(v.index)

client = pymongo.MongoClient('mongodb://panda:panda@127.0.0.1:27018/admin',
                             serverSelectionTimeoutMS=5000)
pos = pd.DataFrame(list(client['panda']['panda_backtest_position'].find(
    {'back_id': BT}, {'_id': 0, 'gmt_create': 1, 'contract_code': 1, 'position': 1})))
client.close()
pos['date'] = pd.to_datetime(pos['gmt_create'])
pos = pos[pos['position'] != 0]
held = {}
for date, group in pos.groupby('date'):
    codes = set(group['contract_code'])
    held[date] = 'G' if '480080.SZ' in codes else ('V' if '480081.SZ' in codes else 'C')
state = pd.Series({d: held.get(d, 'C') for d in nav.index}).sort_index()

dates = nav.loc[START:END].index
rows = []
for date in dates:
    i = nav.index.get_loc(date)
    previous = nav.index[i - 1]
    asset = state.loc[previous]
    rs = nav.loc[date] / nav.loc[previous] - 1
    rg = g.loc[date] / g.loc[previous] - 1
    rv = v.loc[date] / v.loc[previous] - 1
    rm = {'G': rg, 'V': rv, 'C': 0.0}[asset]
    rows.append({'date': date, 'asset': asset, 'strategy': rs, 'growth': rg, 'value': rv,
                 'log_strategy': np.log1p(rs), 'log_value': np.log1p(rv),
                 'growth_effect': np.log1p(rg) - np.log1p(rv) if asset == 'G' else 0.0,
                 'cash_effect': -np.log1p(rv) if asset == 'C' else 0.0,
                 'implementation': np.log1p(rs) - np.log1p(rm)})
daily = pd.DataFrame(rows).set_index('date')

print('=' * 82)
print('2016-03-01 至 2017-10-31：策略相对价值100精确对数收益归因')
print('=' * 82)
print('累计收益: 策略 %+.2f%%  价值100 %+.2f%%  简单差值 %.2fpct'
      % (((1 + daily['strategy']).prod() - 1) * 100,
         ((1 + daily['value']).prod() - 1) * 100,
         ((1 + daily['strategy']).prod() - (1 + daily['value']).prod()) * 100))
log_gap = daily['log_strategy'].sum() - daily['log_value'].sum()
print('对数收益差: %.4f（%.2f个对数百分点），以下三项严格相加等于该差值' % (log_gap, log_gap * 100))
for col, name in [('growth_effect', '持成长而非价值'), ('cash_effect', '空仓而非持有价值'),
                  ('implementation', '交易成本与执行残差')]:
    print('  %-18s %+8.4f（%+7.2f个对数百分点）' % (name, daily[col].sum(), daily[col].sum() * 100))
print('持仓天数: 成长%d / 价值%d / 空仓%d，共%d天'
      % ((daily['asset'] == 'G').sum(), (daily['asset'] == 'V').sum(),
         (daily['asset'] == 'C').sum(), len(daily)))
print('空仓日价值100累计收益: %+.2f%%'
      % (((1 + daily.loc[daily['asset'] == 'C', 'value']).prod() - 1) * 100))
print('持成长日：成长累计 %+.2f%%，同期价值累计 %+.2f%%'
      % (((1 + daily.loc[daily['asset'] == 'G', 'growth']).prod() - 1) * 100,
         ((1 + daily.loc[daily['asset'] == 'G', 'value']).prod() - 1) * 100))
print('执行残差非零天数: %d' % (daily['implementation'].abs() > 1e-10).sum())

monthly = daily.groupby(daily.index.to_period('M')).agg(
    策略=('strategy', lambda x: (1 + x).prod() - 1),
    价值=('value', lambda x: (1 + x).prod() - 1),
    成长=('growth', lambda x: (1 + x).prod() - 1),
    成长天数=('asset', lambda x: (x == 'G').sum()),
    价值天数=('asset', lambda x: (x == 'V').sum()),
    空仓天数=('asset', lambda x: (x == 'C').sum()),
    成长配置贡献=('growth_effect', 'sum'),
    空仓贡献=('cash_effect', 'sum'),
    执行贡献=('implementation', 'sum'))
monthly['策略价值差'] = monthly['策略'] - monthly['价值']
monthly.to_csv(os.path.join(OUT, 'value_gap_monthly_201603_201710.csv'),
               encoding='utf-8-sig', float_format='%.6f')
daily.to_csv(os.path.join(OUT, 'value_gap_daily_201603_201710.csv'),
             encoding='utf-8-sig', float_format='%.8f')

print('\n' + '=' * 82)
print('逐月归因（贡献为对数收益；天数为实际产生收益的持仓）')
print('=' * 82)
print('%-8s %8s %8s %5s %5s %5s %10s %10s %10s'
      % ('月份', '策略', '价值', '成长', '价值', '空仓', '成长配置', '空仓', '执行'))
for month, r in monthly.iterrows():
    print('%-8s %+7.2f%% %+7.2f%% %5d %5d %5d %+9.2f%% %+9.2f%% %+9.2f%%'
          % (month, r['策略'] * 100, r['价值'] * 100, r['成长天数'], r['价值天数'],
             r['空仓天数'], r['成长配置贡献'] * 100, r['空仓贡献'] * 100, r['执行贡献'] * 100))

# 按实际持仓段汇总，使用每日官方策略收益，避免段边界口径误差。
daily['segment'] = (daily['asset'] != daily['asset'].shift(1)).cumsum()
segments = daily.groupby('segment').agg(
    开始=('date', 'min') if 'date' in daily else ('strategy', 'size'),
    策略=('strategy', lambda x: (1 + x).prod() - 1),
    价值=('value', lambda x: (1 + x).prod() - 1),
    成长=('growth', lambda x: (1 + x).prod() - 1),
    持仓=('asset', 'first'), 天数=('asset', 'size'),
    超额对数=('log_strategy', 'sum'))
segments['价值对数'] = daily.groupby('segment')['log_value'].sum()
segments['超额对数'] -= segments['价值对数']
segments['开始'] = daily.groupby('segment').apply(lambda x: x.index[0], include_groups=False)
segments['结束'] = daily.groupby('segment').apply(lambda x: x.index[-1], include_groups=False)
print('\n' + '=' * 82)
print('相对价值损失最大的10个持仓段')
print('=' * 82)
for _, r in segments.nsmallest(10, '超额对数').iterrows():
    print('%s~%s %s %3d天 策略%+7.2f%% 价值%+7.2f%% 成长%+7.2f%% 对数超额%+7.2f%%'
          % (r['开始'].date(), r['结束'].date(), r['持仓'], r['天数'], r['策略'] * 100,
             r['价值'] * 100, r['成长'] * 100, r['超额对数'] * 100))
