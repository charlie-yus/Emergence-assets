# -*- coding: utf-8 -*-
"""Without-replacement stratified IPW sampling and blind negative-control packet builder.

Prevents single-unit strata (which break variance estimation) and keeps blind coder
packets strictly separated from pool-membership keys.
"""
from uuid import uuid4
import numpy as np
import pandas as pd


def stratified_sample(
    df,
    strata_cols,
    n_total=None,
    n_per_stratum=None,
    min_per_stratum=2,
    seed=2026,
    id_col=None,
    auto_collapse_singletons=False,
):
    if df.empty or (n_total is None) == (n_per_stratum is None):
        raise ValueError('Specify exactly one budget on a nonempty frame')
    for budget in (n_total, n_per_stratum, min_per_stratum):
        if budget is not None and (not isinstance(budget, (int, np.integer)) or budget < 1):
            raise ValueError('Positive integer budgets required')
    if id_col is not None:
        if df[id_col].isna().any() or not df[id_col].is_unique:
            raise ValueError('Missing or repeated unit')
        df = df.sort_values(id_col)
    groups = df.groupby(strata_cols, dropna=False, observed=True, sort=True).indices
    cells = [(repr(key), positions) for key, positions in groups.items()]
    alerts = []
    while True:
        sizes = np.array([len(rows) for _, rows in cells])
        draw = np.minimum(sizes, min_per_stratum)
        if n_total is not None:
            if n_total > len(df) or n_total < len(cells):
                raise ValueError('Cannot cover every stratum with this budget')
            if draw.sum() > n_total:
                draw = np.ones_like(sizes)
            remaining = n_total - int(draw.sum())
            if remaining:
                quotas = remaining * (sizes - draw) / (sizes - draw).sum()
                draw += np.floor(quotas).astype(int)
                draw[np.argsort(-(quotas % 1), kind='stable')[: n_total - draw.sum()]] += 1
        else:
            draw = np.minimum(sizes, n_per_stratum)
        bad = np.flatnonzero(draw == 1)
        if not len(bad):
            if (draw < np.minimum(sizes, min_per_stratum)).any():
                raise ValueError('Budget below minimum allocation')
            break
        merge = auto_collapse_singletons and len(cells) > 1
        for index in bad:
            alerts.append(
                dict(
                    stratum=cells[index][0],
                    N_h=int(sizes[index]),
                    n_h=1,
                    action='redesign' if merge else 'block_variance',
                )
            )
        if not merge:
            break
        source = int(bad[0])
        target = min((idx for idx in range(len(cells)) if idx != source), key=lambda idx: sizes[idx])
        name, rows = cells[source]
        other, more = cells[target]
        alerts.append(dict(action='merge', source=name, target=other, N_h=len(rows) + len(more)))
        cells[target] = (other + ' + ' + name, np.concatenate([more, rows]))
        cells.pop(source)
    rng = np.random.default_rng(seed)
    parts = []
    for (name, rows), size, count in zip(cells, sizes, draw):
        part = df.iloc[rng.choice(rows, count, replace=False)].copy()
        parts.append(
            part.assign(
                design_stratum=name,
                N_h=size,
                n_h=count,
                pi_h=count / size,
                ipw_weight=size / count,
                fpc=1 - count / size,
            )
        )
    sample = pd.concat(parts)
    sample.attrs.update(variance_ready=not len(bad), audit_log=alerts, seed=seed)
    return sample, alerts


def build_negative_control_pool(
    df,
    positive_mask,
    near_miss_mask,
    n_pos,
    n_type_b,
    n_type_c,
    seed=2026,
    text_col='text',
):
    """Build a shuffled blind packet (A: positive, B: near-miss, C: zero) plus separate answer key."""
    def mask(values):
        if isinstance(values, pd.Series) and not values.index.equals(df.index):
            raise ValueError('Misaligned mask')
        if len(values) != len(df) or pd.isna(values).any():
            raise ValueError('Invalid mask')
        return np.asarray(pd.array(values, dtype='boolean'), dtype=bool)

    positive, near = mask(positive_mask), mask(near_miss_mask)
    if (positive & near).any():
        raise ValueError('Pools must be disjoint')
    rng = np.random.default_rng(seed)
    rows = [
        (int(pos), pool)
        for pool, eligible, count in [
            ('A', positive, n_pos),
            ('B', near, n_type_b),
            ('C', ~(positive | near), n_type_c),
        ]
        for pos in rng.choice(np.flatnonzero(eligible), count, replace=False)
    ]
    rng.shuffle(rows)
    key = pd.DataFrame(rows, columns=['source_position', 'pool'])
    key['blind_unit_id'] = [uuid4().hex for _ in rows]
    packet = key[['blind_unit_id']].copy()
    packet['text'] = df.iloc[key.source_position.to_numpy(dtype=int)][text_col].to_numpy()
    return packet, key
