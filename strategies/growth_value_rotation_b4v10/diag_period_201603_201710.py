"""比较 2016-03 至 2017-10 策略、价值100、成长100的逐月及累计收益。"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from signal_generator_dct import load_index_data

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, 'results')
nav = pd.read_csv(os.path.join(OUT, 'b4v10_nav.csv'), encoding='utf-8-sig', parse_dates=['date'])
nav = nav.set_index('date')['total_profit']
g, v = load_index_data()
g.index = pd.to_datetime(g.index)
v.index = pd.to_datetime(v.index)

series = {'策略': nav, '价值100': v, '成长100': g}
start, end = pd.Timestamp('2016-03-01'), pd.Timestamp('2017-10-31')
months = pd.period_range('2016-03', '2017-10', freq='M')
rows = []
for month in months:
    row = {'月份': str(month)}
    for name, s in series.items():
        current = s.loc[:month.end_time].iloc[-1]
        previous = s.loc[:month.start_time - pd.Timedelta(days=1)].iloc[-1]
        row[name] = (current / previous - 1) * 100
    rows.append(row)

result = pd.DataFrame(rows)
result['策略累计'] = (1 + result['策略'] / 100).cumprod() * 100 - 100
result['价值100累计'] = (1 + result['价值100'] / 100).cumprod() * 100 - 100
result['成长100累计'] = (1 + result['成长100'] / 100).cumprod() * 100 - 100
result.to_csv(os.path.join(OUT, 'period_201603_201710.csv'), index=False,
              encoding='utf-8-sig', float_format='%.4f')

print(result[['月份', '策略', '价值100', '成长100']].to_string(
    index=False, formatters={c: lambda x: f'{x:+.2f}%' for c in ['策略', '价值100', '成长100']}))
print('\n区间累计（2016-02-29收盘至2017-10-31收盘）')
for name in ['策略', '价值100', '成长100']:
    print(f'  {name:<5} {result[name + "累计"].iloc[-1]:+.2f}%')
print('\n各年度分段')
for year, part in result.groupby(result['月份'].str[:4]):
    print(year, '  '.join(f'{name}{(1 + part[name] / 100).prod() - 1:+.2%}'
                          for name in ['策略', '价值100', '成长100']))
