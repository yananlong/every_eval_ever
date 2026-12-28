"""Summarize completed structural fits against the frozen selected L3 control."""

import json
from pathlib import Path

import likelihood_score as ls
import numpy as np
import pandas as pd
from structural_model import ARMS

ROOT = Path('eci_work/structural_repairs')
SELECTED = Path('eci_work/likelihood_pilot_retries/metric_v1/selected')


def main():
    out = ROOT / 'summary'
    out.mkdir(parents=True, exist_ok=True)
    gate = {('L3', f): True for f in map(str, range(5))}
    statuses, ppc, cv_tables, proxies, shape_rows, pair_rows = [], [], [], [], [], []
    control_proxy_chains, control_source = None, None
    baseline = pd.read_csv(SELECTED / 'cv_rows.csv', dtype={'fold': str})
    baseline = baseline[baseline.arm == 'L3'].copy()
    assert len(baseline) == 2704 and not baseline.row.duplicated().any()
    base_proxy = pd.read_csv(SELECTED / 'score_proxies.csv')
    base_proxy = base_proxy[base_proxy.arm == 'L3'].copy().fillna({'domain': ''})
    for arm in ARMS:
        for fold in ('full', *map(str, range(5))):
            path = ROOT / 'fits' / arm / fold
            status_file = path / 'status.json'
            if not status_file.exists():
                continue
            info = json.loads(status_file.read_text())
            passed = info.get('passed', False)
            gate[(arm, fold)] = passed
            statuses.append({k: info.get(k) for k in (
                'arm', 'fold', 'status', 'passed', 'sampled_gate_passed',
                'predictive_gate_passed', 'divergences', 'depth_hits',
                'sampling_seconds', 'finishing_seconds', 'mean_steps', 'mean_acceptance')})
            if info['status'] != 'complete':
                continue
            label = 'convergence_passing' if passed else 'provisional_failed_gate'
            if fold != 'full':
                table = pd.read_csv(path / f'rows_{arm}_{fold}.csv', dtype={'fold': str})
                table['status'] = label
                cv_tables.append(table)
                continue
            table = pd.read_csv(path / f'ppc_{arm}_full.csv')
            table['status'] = label
            ppc.append(table)
            shape = pd.read_csv(path / f'ppc_benchmarks_{arm}_full.csv')
            control_shape = pd.read_csv(SELECTED / 'ppc_benchmarks_L3_full.csv')
            shape = shape.merge(control_shape, on='benchmark', suffixes=('_candidate', '_control'), validate='one_to_one')
            shape['candidate_arm'], shape['status'] = arm, label
            shape['delta_T1_general'] = shape.T1_general_candidate - shape.T1_general_control
            shape['delta_T1_domain'] = shape.T1_domain_candidate - shape.T1_domain_control
            shape_rows.append(shape)
            pairs = pd.read_csv(path / f'ppc_pairs_{arm}_full.csv')
            control_pairs = pd.read_csv(SELECTED / 'ppc_pairs_L3_full.csv')
            keys = ['benchmark_a', 'benchmark_b', 'category']
            pairs = pairs.merge(control_pairs, on=keys, suffixes=('_candidate', '_control'), validate='one_to_one')
            pairs['candidate_arm'], pairs['status'] = arm, label
            pairs['delta_q'] = pairs.q_candidate - pairs.q_control
            pairs['delta_signed_r'] = pairs.signed_r_candidate - pairs.signed_r_control
            pair_rows.append(pairs)
            source = json.loads((path / f'source_{arm}_full.json').read_text())
            with np.load(path / f'derived_{arm}_full.npz') as data:
                dm = data['expected_score_model_domain_mean'] * 100
                ov = data['expected_score_model_overall_mean'] * 100
                dm_chain = data['expected_score_model_domain_chain_mean'] * 100
                ov_chain = data['expected_score_model_overall_chain_mean'] * 100
            if control_proxy_chains is None:
                control_source = json.loads((SELECTED / 'source_L3_full.json').read_text())
                with np.load(SELECTED / 'derived_L3_full.npz') as data:
                    control_proxy_chains = {
                        'model_domain': data['expected_score_model_domain'].mean(axis=1) * 100,
                        'model_overall': data['expected_score_model_overall'].mean(axis=1) * 100,
                    }
            for metadata_field in ('model_domain_labels', 'model_overall_indices'):
                if source[metadata_field] != control_source[metadata_field]:
                    raise ValueError(f'Control and candidate {metadata_field} differ')
            dm_mcse = dm_chain.std(axis=0, ddof=1) / 2
            ov_mcse = ov_chain.std(axis=0, ddof=1) / 2
            base_dm_mcse = control_proxy_chains['model_domain'].std(axis=0, ddof=1) / 2
            base_ov_mcse = control_proxy_chains['model_overall'].std(axis=0, ddof=1) / 2
            for val, mcse, base_mcse, item in zip(dm, dm_mcse, base_dm_mcse, source['model_domain_labels']):
                proxies.append(dict(arm=arm, scope='model_domain', model_index=item['model_index'],
                                    model=item['model'], domain=item['domain'], value=val, status=label,
                                    n_observed_benchmarks=item['n_observed_benchmarks'],
                                    candidate_mcse=mcse, control_mcse=base_mcse,
                                    delta_mcse=np.hypot(mcse, base_mcse)))
            labels = source['fit_metadata']['model_labels']
            for val, mcse, base_mcse, i, n in zip(ov, ov_mcse, base_ov_mcse, source['model_overall_indices'], source['model_overall_domain_counts']):
                proxies.append(dict(arm=arm, scope='model_overall', model_index=i, model=labels[i],
                                    domain='', value=val, status=label, n_supported_domains=n,
                                    candidate_mcse=mcse, control_mcse=base_mcse,
                                    delta_mcse=np.hypot(mcse, base_mcse)))
    pd.DataFrame(statuses).to_csv(out / 'jobs.csv', index=False)
    control_ppc = pd.read_csv(SELECTED / 'ppc_L3_full.csv')
    control_ppc['status'] = 'convergence_passing'
    pd.concat([control_ppc, *ppc], ignore_index=True).to_csv(out / 'ppc.csv', index=False)
    if shape_rows:
        pd.concat(shape_rows, ignore_index=True).to_csv(out / 'benchmark_shape_comparison.csv', index=False)
        pd.concat(pair_rows, ignore_index=True).to_csv(out / 'signed_pair_comparison.csv', index=False)
    if cv_tables:
        cv = pd.concat(cv_tables, ignore_index=True)
        cv.to_csv(out / 'cv_rows.csv', index=False)
        summaries, pairs, calibration = [], [], []
        for arm, candidate in cv.groupby('arm'):
            folds = sorted(candidate.fold.unique())
            for f in ['all_available', *folds]:
                table = candidate if f == 'all_available' else candidate[candidate.fold == f]
                status = 'convergence_passing' if all(gate.get((arm, x), False) for x in table.fold.unique()) else 'provisional_failed_gate'
                for label, part in [('all', table), *[(str(k), g) for k, g in table.groupby('category')]]:
                    summaries.append(dict(arm=arm, fold=f, category=label, status=status, **ls.describe_cv(part)))
            joined = candidate.merge(baseline, on=['row', 'fold'], suffixes=('_a', '_b'), validate='one_to_one')
            if len(joined) != len(candidate) or not (joined.model_id_a == joined.model_id_b).all() or not (joined.benchmark_a == joined.benchmark_b).all():
                raise ValueError('Held-out row mismatch with frozen control')
            if not np.allclose(joined.clipped_y_a, joined.clipped_y_b, atol=0, rtol=0):
                raise ValueError('Held-out outcomes differ from selected control')
            scopes = [('all_available', 'all', joined)]
            scopes += [('fold', k, g) for k, g in joined.groupby('fold')]
            scopes += [('category', k, g) for k, g in joined.groupby('category_a')]
            scopes += [('benchmark', k, g) for k, g in joined.groupby('benchmark_a')]
            scopes += [('domain', k, g) for k, g in joined.groupby('domain_a')]
            cuts = pd.cut(joined.clipped_y_a, [-.001, .1, .3, .7, .9, 1.001],
                          labels=['low', 'low_middle', 'middle', 'high_middle', 'high'],
                          include_lowest=True).astype('string')
            cuts = cuts.mask(joined.category_a == 'zero', 'zero')
            cuts = cuts.mask(joined.category_a == 'one', 'one')
            scopes += [('score_band', str(k), g) for k, g in joined.groupby(cuts, observed=True)]
            for scope, label, part in scopes:
                if len(part):
                    pairs.append(ls.paired_summary(part, arm, 'L3', scope, str(label), gate))
            reference = baseline[baseline.row.isin(candidate.row)]
            for evaluated, table in ((arm, candidate), ('L3', reference)):
                status = 'convergence_passing' if all(gate.get((arm, x), False) for x in candidate.fold.unique()) else 'provisional_failed_gate'
                bands = pd.cut(table.clipped_y, [-.001, .1, .3, .7, .9, 1.001],
                               labels=['low', 'low_middle', 'middle', 'high_middle', 'high'],
                               include_lowest=True).astype('string')
                bands = bands.mask(table.category == 'zero', 'zero').mask(table.category == 'one', 'one')
                groups = [('all', 'all', table)]
                groups += [('benchmark', k, g) for k, g in table.groupby('benchmark')]
                groups += [('domain', k, g) for k, g in table.groupby('domain')]
                groups += [('score_band', str(k), g) for k, g in table.groupby(bands, observed=True)]
                for scope, label, part in groups:
                    if not len(part):
                        continue
                    calibration.append(dict(matched_candidate=arm, evaluated_arm=evaluated,
                                            scope=scope, group=label, status=status,
                                            mean_prediction=part.predictive_mean.mean(),
                                            mean_observed=part.clipped_y.mean(), **ls.describe_cv(part)))
        pd.DataFrame(summaries).to_csv(out / 'cv_summary.csv', index=False)
        pd.DataFrame(pairs).to_csv(out / 'cv_paired.csv', index=False)
        pd.DataFrame(calibration).to_csv(out / 'cv_calibration.csv', index=False)
    if proxies:
        candidate = pd.DataFrame(proxies)
        keys = ['scope', 'model_index', 'model', 'domain']
        reference = base_proxy[keys + ['value']]
        combined = candidate.merge(reference, on=keys, suffixes=('_candidate', '_control'), validate='many_to_one')
        if len(combined) != len(candidate):
            raise ValueError('Observed-support score proxy mismatch')
        combined['delta_points'] = combined.value_candidate - combined.value_control
        combined.to_csv(out / 'score_proxy_paired.csv', index=False)
        summary = []
        for (arm, scope), part in combined.groupby(['arm', 'scope']):
            d = part.delta_points
            summary.append(dict(arm=arm, scope=scope, status=part.status.iloc[0], n=len(part),
                                mean_signed=d.mean(), median_abs=np.median(np.abs(d)),
                                p90_abs=np.quantile(np.abs(d), .9), max_abs=np.max(np.abs(d)),
                                median_delta_mcse=part.delta_mcse.median(), max_delta_mcse=part.delta_mcse.max()))
        domains = combined[combined.scope == 'model_domain']
        for (arm, domain), part in domains.groupby(['arm', 'domain']):
            d = part.delta_points
            summary.append(dict(arm=arm, scope='model_domain_by_domain', domain=domain,
                                status=part.status.iloc[0], n=len(part), mean_signed=d.mean(),
                                median_abs=np.median(np.abs(d)), p90_abs=np.quantile(np.abs(d), .9),
                                max_abs=np.max(np.abs(d)), median_delta_mcse=part.delta_mcse.median(),
                                max_delta_mcse=part.delta_mcse.max()))
        pd.DataFrame(summary).to_csv(out / 'score_proxy_summary.csv', index=False)
    print(f'{len(statuses)} jobs tracked; {sum(bool(x.get("passed")) for x in statuses)} passing; '
          f'{len(cv_tables)} scored folds', flush=True)


if __name__ == '__main__':
    main()
