"""B4V11 验证：① vol_gate_mode='none' 与 B4V10 逐行一致 ② 默认配置(tier 37日 65/70)与手工覆盖等价。

用法: python verify_b4v11.py
"""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

D11 = os.path.dirname(os.path.abspath(__file__))
D10 = os.path.join(os.path.dirname(D11), 'growth_value_rotation_b4v10')


def load_mod(tag, path):
    spec = importlib.util.spec_from_file_location(tag, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    p11 = load_mod('p11', os.path.join(D11, 'params.py'))
    p10 = load_mod('p10', os.path.join(D10, 'params.py'))
    sys.path.insert(0, D11)
    g11 = load_mod('g11', os.path.join(D11, 'signal_generator_dct.py'))
    sys.path.insert(0, D10)
    g10 = load_mod('g10', os.path.join(D10, 'signal_generator_dct.py'))

    g, v = g10.load_index_data()
    df10 = g10.generate_signals(g, v, dict(p10.BASELINE_PARAMS))
    p_none = dict(p11.BASELINE_PARAMS)
    p_none['vol_gate_mode'] = 'none'
    df11 = g11.generate_signals(g, v, p_none)
    m = df10.merge(df11, on=['date', 'symbol'], suffixes=('_10', '_11'))
    diff_w = float((m['weight_10'] - m['weight_11']).abs().max())
    diff_s = int((m['signal_10'] != m['signal_11']).sum())
    print('① none 模式 vs B4V10: 共同行=%d 最大权重差=%.10f 信号差异=%d -> %s' % (
        len(m), diff_w, diff_s, 'PASS' if diff_w == 0 and diff_s == 0 else 'FAIL'))

    # ② 默认配置(tier 37d: 65~70 半仓, >70 空仓) vs 手工覆盖权重
    p = dict(p11.BASELINE_PARAMS)
    mode = p.get('vol_gate_mode', 'none')
    win = int(p.get('vol_gate_window', 37))
    thr = float(p.get('vol_gate_thr', 65.0))
    thr2 = float(p.get('vol_gate_thr2', 70.0))
    dfc = g11.generate_signals(g, v, p)
    vol = g.pct_change().rolling(win).std() * np.sqrt(250) * 100
    hi_dates = {d.strftime('%Y%m%d') for d in vol[vol > thr].dropna().index}
    full_dates = {d.strftime('%Y%m%d') for d in vol[vol > thr2].dropna().index}
    half_dates = hi_dates - full_dates
    manual = df10.copy()
    m_half = manual['date'].isin(half_dates)
    m_cash = manual['date'].isin(full_dates)
    manual.loc[m_half, 'weight'] = manual.loc[m_half, 'weight'] * 0.5
    manual.loc[m_cash, 'weight'] = 0.0
    manual.loc[m_cash, 'signal'] = 'sell'
    mm = manual.merge(dfc, on=['date', 'symbol'], suffixes=('_man', '_gate'))
    diff2 = float((mm['weight_man'] - mm['weight_gate']).abs().max())
    ok = (mode == 'tier') and diff2 == 0
    print('② 默认 %s/%dd/thr=%g/thr2=%g vs 手工覆盖: 半仓日=%d 空仓日=%d 最大权重差=%.10f -> %s' % (
        mode, win, thr, thr2, len(half_dates), len(full_dates), diff2, 'PASS' if ok else 'FAIL'))


if __name__ == '__main__':
    main()
