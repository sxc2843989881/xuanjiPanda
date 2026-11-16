"""B4V9 vs B4V10 逐年真实收益对比（定位 HAD 的收益来源与代价年份）。"""
import os
import sys

sys.path.insert(0, r'c:\XuanJLH\pandaai\panda_quantflow\src')

import pandas as pd
import pymongo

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


nav9, nav10 = load_nav(BT9), load_nav(BT10)
client.close()

print('%-6s %10s %10s %10s' % ('年份', 'B4V9', 'B4V10', 'HAD差值'))
print('-' * 40)
for y in range(2013, 2027):
    i9 = nav9.index[nav9.index.year == y]
    i10 = nav10.index[nav10.index.year == y]
    if len(i9) < 2 or len(i10) < 2:
        continue
    b9 = nav9.index[nav9.index < i9[0]]
    b10 = nav10.index[nav10.index < i10[0]]
    if len(b9) == 0:
        continue
    r9 = nav9.loc[i9[-1]] / nav9.loc[b9[-1]] - 1
    r10 = nav10.loc[i10[-1]] / nav10.loc[b10[-1]] - 1
    print('%d %9.2f%% %9.2f%% %+9.2f%%' % (y, r9 * 100, r10 * 100, (r10 - r9) * 100))
