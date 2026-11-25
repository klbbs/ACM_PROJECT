"""Presentation of a delivered problem's difficulty, using its frozen evidence."""
from decimal import Decimal, ROUND_HALF_UP

from acmweb.difficulty_estimates import ATCODER_MODELS
from .base_filter import sample, sample_rating
from .difficulty import CF_RATING_SOURCE

POLICY = 'hermes_display_v2'
WEIGHTS = {'final_ai_report': 100, 'contest_statistics': 55, 'cf_official': 45,
           'atcoder_quantile': 30, 'platform_success': 20}


def display_estimate(problem, assessment):
    # Only invoked after validating the final SolutionReport and admission score.
    # Never include the short review or the already blended prefilter estimate.
    evidence = problem['score_evidence']
    components = []
    omitted = []

    def include(key, label, rating, source, **details):
        components.append({'key': key, 'label': label, 'rating': rating,
                           'weight': WEIGHTS[key], 'source': source, **details})

    include('final_ai_report', 'AI 报告', assessment['rating'], 'report.difficulty_assessment')
    platform = problem.get('platform')
    if platform == 'codeforces':
        stats = problem.get('contest_statistics') or {}
        raw = evidence.get('evidence') or {}
        # The scorer has already validated sample size, time, scope and identity.
        # Require explicit completeness, exact task identity and a known unit too.
        if (evidence.get('empirical_rating') is not None
                and stats.get('complete') is True and raw.get('participant_unit') in {'person', 'team'}
                and problem['id'] == f"codeforces:{stats.get('contest_id')}-{stats.get('problem_index')}"
                and raw.get('source')):
            include('contest_statistics', '比赛通过率折算', evidence['empirical_rating'], raw['source'],
                    accepted_participants=raw['accepted_participants'], participants=raw['participants'],
                    participant_unit=raw['participant_unit'], denominator='all_contest_participants',
                    contest_id=stats['contest_id'], problem_index=stats['problem_index'],
                    observed_at=raw['observed_at'])
        else:
            omitted.append('缺少合格的本题完整比赛榜统计')
        if evidence.get('official_rating') is not None:
            include('cf_official', 'CF 官方', evidence['official_rating'], CF_RATING_SOURCE)
        else:
            omitted.append('无 CF 官方难度')
    else:
        if platform == 'atcoder':
            center = evidence.get('quantile_rating')
            if evidence.get('method') == 'task_distribution_quantile_v1' and type(center) is int:
                include('atcoder_quantile', 'AtCoder 分位估算', center, ATCODER_MODELS,
                        reference_count=evidence['reference_count'], statistics_count=evidence['statistics_count'],
                        percentile=problem['atcoder_difficulty_percentile'], source_urls=evidence['source_urls'])
            else:
                omitted.append('缺少可换算的 AtCoder 题目分位')
        stats = sample(problem)
        raw_stats = problem.get('submission_statistics') or {}
        if stats and (platform != 'atcoder' or raw_stats.get('standings_fixed') is True):
            by_attempt = stats['rate_unit'] == 'participant'
            include('platform_success', '尝试者通过率估算' if by_attempt else '提交通过率估算',
                    sample_rating(stats), **stats,
                    numerator=raw_stats['accepted_participants' if by_attempt else 'accepted_count'],
                    denominator='attempted_participants' if by_attempt else 'all_submissions',
                    contest_id=raw_stats.get('contest_id'))
        else:
            if not raw_stats:
                omitted.append('题库尚无本题通过率样本')
            elif stats:
                omitted.append('AtCoder 比赛榜未确认定榜')
            else:
                omitted.append('本题通过率样本量、来源或口径未通过校验')

    total = sum(c['weight'] for c in components)
    values = [Decimal(str(c['rating'])) for c in components]
    weighted = sum(value * c['weight'] for value, c in zip(values, components))
    rating = int((weighted / total).to_integral_value(rounding=ROUND_HALF_UP))
    terms = [f"{c['label']} {format(v.normalize(), 'f')}×{c['weight']}" for v, c in zip(values, components)]
    formula = '(' + ' + '.join(terms) + f') ÷ {total}'
    description = f'预估难度 {rating} 分（{formula}，四舍五入）'
    if omitted:
        description += '；' + '、'.join(omitted)
    return {'policy': POLICY, 'rating': rating, 'components': components, 'weight_sum': total,
            'rounding': 'half_up_integer', 'omitted_reasons': omitted, 'display_text': description}
