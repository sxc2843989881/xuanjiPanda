"""B4V10 验证：① 与 B4V9 逐字节一致（HAD 关闭）② HAD 内部实现与外部调度等价 ③ 官方引擎终验。

用法: python verify_b4v10.py
"""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

D10 = os.path.dirname(os.path.abspath(__file__))
D9 = os.path.join(os.path.dirname(D10), 'growth_value_rotation_b4v9')
sys.path.insert(0, D10)
sys.path.insert(0, r'c:\XuanJLH\pandaai\panda_quantflow\src')

OUT = os.path.join(D10, 'results')
os.makedirs(OUT, exist_ok=True)


def load_version(d, tag):
    """按目录加载该版本的 params + signal_generator，返回 (params, generator)。"""
    saved = sys.modules.get('params')
    sys.path.insert(0, d)
    try:
        pspec = importlib.util.spec_from_file_location(
            tag + '_params', os.path.join(d, 'params.py'))
        pm = importlib.util.module_from_spec(pspec)
        sys.modules['params'] = pm
        pspec.loader.exec_module(pm)
        gspec = importlib.util.spec_from_file_location(
            tag + '_gen', os.path.join(d, 'signal_generator_dct.py'))
        gm = importlib.util.module_from_spec(gspec)
        sys.modules[tag + '_gen'] = gm
        gspec.loader.exec_module(gm)
        return pm, gm
    finally:
        sys.path.remove(d)
        if saved is not None:
            sys.modules['params'] = saved
        else:
            sys.modules.pop('params', None)


def weights(gen, P, p):
    g, v = gen.load_index_data()
    sig = gen.generate_signals(g, v, p)
    sig['date'] = pd.to_datetime(sig['date'])
    return (sig.pivot(index='date', columns='symbol', values='weight')
            .fillna(0).sort_index())


def raw_schedule(gen, P, thr=15, fast=4, slow=5):
    """外部计算逐次翻转的 DC 列表（研究口径），用于与内部实现比对。"""
    g, v = gen.load_index_data()
    ratio = g / v
    dev = ratio / ratio.rolling(20).mean() - 1
    t = dev / dev.rolling(20).std()
    s = np.sign(t)
    flip = ((s != s.shift(1)) & s.notna() & s.shift(1).notna() & (s != 0) & (s.shift(1) != 0))
    idx = np.where(flip.values)[0]
    sched = np.full(len(idx), slow, dtype=int)
    for k in range(1, len(idx)):
        if idx[k] - idx[k - 1] >= thr:
            sched[k] = fast
    return sched


def main():
    P10, gen10 = load_version(D10, 'b4v10')
    P9, gen9 = load_version(D9, 'b4v9')

    print('=' * 20, '① HAD 关闭时与 B4V9 逐字节一致', '=' * 20)
    p9 = dict(P9.BASELINE_PARAMS)
    w9 = weights(gen9, P9, p9)
    p10_off = dict(P10.BASELINE_PARAMS)
    p10_off['dc_sched_mode'] = 'none'
    w10_off = weights(gen10, P10, p10_off)
    common = w9.index.intersection(w10_off.index)
    diff = (w9.loc[common] - w10_off.loc[common]).abs().max().max()
    print('  B4V9 行数=%d  B4V10(off) 行数=%d  共同行=%d' % (len(w9), len(w10_off), len(common)))
    print('  权重最大差异 = %.10f  →  %s' % (diff, 'PASS' if diff == 0 else 'FAIL'))
    if diff != 0:
        raise SystemExit('一致性校验失败，终止')

    print('\n' + '=' * 20, '② HAD 内部实现 ≡ 外部调度', '=' * 20)
    sched = raw_schedule(gen10, P10, thr=15)
    p10_ext = dict(P10.BASELINE_PARAMS)
    p10_ext['dc_sched_mode'] = 'none'
    p10_ext['dc_flip_values'] = list(map(int, sched))
    w_ext = weights(gen10, P10, p10_ext)
    p10_on = dict(P10.BASELINE_PARAMS)
    w_on = weights(gen10, P10, p10_on)
    common = w_ext.index.intersection(w_on.index)
    diff2 = (w_ext.loc[common] - w_on.loc[common]).abs().max().max()
    print('  翻转数=%d  DC=4 占比=%.1f%%' % (len(sched), (sched == 4).mean() * 100))
    print('  权重最大差异 = %.10f  →  %s' % (diff2, 'PASS' if diff2 == 0 else 'FAIL'))
    if diff2 != 0:
        raise SystemExit('内部实现等价性校验失败，终止')

    print('\n' + '=' * 20, '③ 官方引擎终验', '=' * 20)
    from strategy_shell import run_backtest, read_result
    rows = []
    cases = [
        ('B4V9 基线（固定DC=5）', 'none', 15),
        ('B4V10 HAD T=15（生产配置）', 'hold', 15),
        ('B4V10 HAD T=12（敏感性）', 'hold', 12),
        ('B4V10 HAD T=18（敏感性）', 'hold', 18),
    ]
    for label, mode, thr in cases:
        p = dict(P10.BASELINE_PARAMS)
        p['dc_sched_mode'] = mode
        p['dc_sched_threshold'] = thr
        sig = gen10.generate_signals(*gen10.load_index_data(), p)
        bt, elapsed = run_backtest(sig)
        r = read_result(bt)
        if r is None:
            print('  %-30s 无结果 bt=%s' % (label, bt), flush=True)
            continue
        calmar = r['annual_ret'] / abs(r['max_dd']) if r['max_dd'] else 0
        rows.append({'scheme': label, 'backtest_id': bt,
                     'annual_pct': round(r['annual_ret'] * 100, 2),
                     'max_dd_pct': round(r['max_dd'] * 100, 2),
                     'sharpe': round(r['sharpe'], 3), 'calmar': round(calmar, 3)})
        print('  %-30s 年化=%6.2f%%  回撤=%7.2f%%  Sharpe=%.3f  Calmar=%.3f  (%.0fs)'
              % (label, r['annual_ret'] * 100, r['max_dd'] * 100, r['sharpe'],
                 calmar, elapsed), flush=True)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, 'b4v10_official.csv'), index=False, encoding='utf-8-sig')
    if len(df) >= 2:
        b = df.iloc[0]
        h = df.iloc[1]
        print('\n  终验差值: 年化 %+.2fpct  回撤 %+.2fpct  Sharpe %+.3f'
              % (h['annual_pct'] - b['annual_pct'], h['max_dd_pct'] - b['max_dd_pct'],
                 h['sharpe'] - b['sharpe']))


if __name__ == '__main__':
    main()
