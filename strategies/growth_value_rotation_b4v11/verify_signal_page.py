"""B4V11 线上信号页对拍：生产信号、VIG关闭回归B4V10、历史截断一致性。"""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

ROOT = r'c:\XuanJLH\pandaai'
PAGE = os.path.join(ROOT, 'signal_page_b4', 'generate.py')
PAGE_DATA = os.path.join(ROOT, 'signal_page_b4', 'data')
ENGINE_DATA = r'c:\temp_v72_data'
B4V11_DIR = os.path.join(ROOT, 'strategies', 'growth_value_rotation_b4v11')
B4V10_DIR = os.path.join(ROOT, 'strategies', 'growth_value_rotation_b4v10')
OUT = os.path.join(B4V11_DIR, 'results')


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_version(directory, tag):
    saved = sys.modules.get('params')
    sys.path.insert(0, directory)
    try:
        pspec = importlib.util.spec_from_file_location(
            tag + '_params', os.path.join(directory, 'params.py'))
        params = importlib.util.module_from_spec(pspec)
        sys.modules['params'] = params
        pspec.loader.exec_module(params)
        gspec = importlib.util.spec_from_file_location(
            tag + '_gen', os.path.join(directory, 'signal_generator_dct.py'))
        gen = importlib.util.module_from_spec(gspec)
        sys.modules[tag + '_gen'] = gen
        gspec.loader.exec_module(gen)
        return params, gen
    finally:
        sys.path.remove(directory)
        if saved is not None:
            sys.modules['params'] = saved
        else:
            sys.modules.pop('params', None)


def load_pair(data_dir):
    frames = []
    for code in ('480080', '480081'):
        df = pd.read_csv(os.path.join(data_dir, f'index_{code}.csv'))
        df['date'] = pd.to_datetime(df['date'])
        df['close'] = pd.to_numeric(df['close'], errors='coerce')
        frames.append(df.set_index('date')['close'].astype(float).sort_index().dropna())
    common = frames[0].index.intersection(frames[1].index)
    return frames[0].loc[common], frames[1].loc[common]


def compare(label, page_mod, page_params, gen, strategy_params, g, v):
    page_df = page_mod.compute_signals(g, v, page_params)[['dir', 'wt']].copy()
    _, directions, weights = gen.generate_signals(
        g, v, {**strategy_params, '_debug_dir': True})
    strategy = pd.DataFrame({'dir_s': directions, 'wt_s': weights})
    strategy.index = pd.to_datetime(strategy.index)
    merged = page_df.join(strategy, how='inner')
    dir_bad = merged['dir'] != merged['dir_s']
    wt_diff = (merged['wt'] - merged['wt_s']).abs()
    wt_bad = wt_diff > 1e-6
    ok = not dir_bad.any() and not wt_bad.any()
    print(f'\n[{label}]')
    print(f'  对齐交易日={len(merged)}  方向不一致={int(dir_bad.sum())}  '
          f'权重不一致={int(wt_bad.sum())}  最大权重差={wt_diff.max():.2e}')
    print(f'  结论: {"PASS" if ok else "FAIL"}')
    if not ok:
        print(merged.loc[dir_bad | wt_bad].head(10))
    return ok, page_df


def check_prefix(page_mod, params, full, g, v):
    positions = [250, 1000, 2000, len(g) - 5, len(g) - 4,
                 len(g) - 3, len(g) - 2, len(g) - 1, len(g)]
    positions = sorted({p for p in positions if 1 <= p <= len(g)})
    failures = []
    for pos in positions:
        part = page_mod.compute_signals(g.iloc[:pos], v.iloc[:pos], params)
        date = part.index[-1]
        expected = full.loc[date]
        actual = part.iloc[-1]
        if (actual['dir'] != expected['dir']
                or abs(actual['wt'] - expected['wt']) > 1e-6):
            failures.append(date)
        print(f'  截至{date.date()}  dir={actual["dir"]:<6} wt={actual["wt"]:.2f}  '
              f'{"PASS" if date not in failures else "FAIL"}')
    return not failures


def main():
    print('=' * 68)
    print('B4V11 线上信号页对拍验证')
    print('=' * 68)
    os.makedirs(OUT, exist_ok=True)
    g, v = load_pair(PAGE_DATA)
    if os.path.isdir(ENGINE_DATA):
        eg, ev = load_pair(ENGINE_DATA)
        for name, page, engine in (('成长100', g, eg), ('价值100', v, ev)):
            overlap = page.index.intersection(engine.index)
            ratio = (page.loc[overlap] / engine.loc[overlap]).replace(
                [np.inf, -np.inf], np.nan).dropna()
            print(f'  {name}: 页面{len(page)}天/引擎{len(engine)}天, '
                  f'重叠{len(overlap)}天, 比值均值={ratio.mean():.6f}, '
                  f'标准差={ratio.std():.2e}')

    page_mod = load_module('signal_page_b4v11_generate', PAGE)
    p11, gen11 = load_version(B4V11_DIR, 'b4v11')
    p10, gen10 = load_version(B4V10_DIR, 'b4v10')

    ok_a, page_a = compare(
        'A. B4V11生产配置：线上 vs 策略生成器',
        page_mod, page_mod.B4_PARAMS, gen11, p11.BASELINE_PARAMS, g, v)
    page_off = {**page_mod.B4_PARAMS, 'vol_gate_mode': 'none'}
    ok_b, _ = compare(
        'B. VIG关闭回归：线上 vs B4V10',
        page_mod, page_off, gen10, p10.BASELINE_PARAMS, g, v)

    print('\n[C. 历史截断重算：最新信号必须与全量结果一致]')
    ok_c = check_prefix(page_mod, page_mod.B4_PARAMS, page_a, g, v)

    print('\n[D. 最新10个交易日信号]')
    latest = page_a.tail(10).copy()
    latest.index = latest.index.strftime('%Y-%m-%d')
    print(latest.to_string())
    latest.to_csv(os.path.join(OUT, 'signal_page_latest.csv'), encoding='utf-8-sig')

    print('\n' + '=' * 68)
    print(f'总结: 生产对拍={"PASS" if ok_a else "FAIL"}  '
          f'VIG关闭回归={"PASS" if ok_b else "FAIL"}  '
          f'截断一致={"PASS" if ok_c else "FAIL"}')
    print('=' * 68)
    sys.exit(0 if ok_a and ok_b and ok_c else 1)


if __name__ == '__main__':
    main()
