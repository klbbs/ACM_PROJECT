from decimal import Decimal, ROUND_HALF_UP

import pytest

from acmhermes.base_filter import score
from acmhermes.display_difficulty import display_estimate


def cf_problem(**changes):
    stats = dict(source='codeforces.contest.standings', scope='contest', complete=True,
                 observed_at=1700000000, participants=500, accepted_participants=80,
                 contest_id=123, problem_index='A', participant_unit='person')
    row = {'id': 'codeforces:123-A', 'platform': 'codeforces', 'contest_id': 123,
           'difficulty': 1900, 'contest_statistics': {**stats, **changes}}
    row['score_evidence'] = score(row, 1800, 1800)
    return row


def test_published_components_reproduce_final_score_without_counting_prefilter_again():
    problem = cf_problem()
    result = display_estimate(problem, {'rating': 1800.5})
    official, empirical = 1900, problem['score_evidence']['empirical_rating']
    assert [part['rating'] for part in result['components']] == [1800.5, empirical, official]
    assert result['components'][1]['source'] == problem['score_evidence']['evidence']['source']
    expected = (Decimal('1800.5') * 100 + Decimal(str(empirical)) * 55 + official * 45) / 200
    assert result['rating'] == int(expected.to_integral_value(rounding=ROUND_HALF_UP))
    sample = result['components'][1]
    assert '比赛通过率折算' in result['display_text']
    assert (sample['accepted_participants'], sample['participants'], sample['participant_unit'],
            sample['denominator']) == (80, 500, 'person', 'all_contest_participants')
    assert result['weight_sum'] == 200
    assert str(empirical) in result['display_text']


@pytest.mark.parametrize('changes', [{'complete': False}, {'participants': 99}, {'contest_id': 124},
                                     {'problem_index': 'B'}, {'participant_unit': 'unspecified'}])
def test_unqualified_statistics_have_no_weight(changes):
    result = display_estimate(cf_problem(**changes), {'rating': 1800})
    assert result['rating'] == 1831 and result['weight_sum'] == 145
    assert [c['key'] for c in result['components']] == ['final_ai_report', 'cf_official']


@pytest.mark.parametrize('platform', ['atcoder', 'luogu', 'nowcoder', 'codeforces'])
def test_low_confidence_statistics_only_use_final_ai_with_half_up(platform):
    row = {'id': platform + ':test', 'platform': platform, 'score_evidence':
           {'confidence': 'low', 'estimated_rating': 1900, 'empirical_rating': 1900}}
    result = display_estimate(row, {'rating': 1800.5})
    assert result['rating'] == 1801 and result['weight_sum'] == 100


def test_unrated_gym_can_use_its_complete_standings():
    row = cf_problem(contest_id=100123)
    row.update(id='codeforces:100123-A', contest_id=100123, difficulty=None)
    row['score_evidence'] = score(row, 1800, 1800)
    result = display_estimate(row, {'rating': 1800})
    assert [c['key'] for c in result['components']] == ['final_ai_report', 'contest_statistics']
    assert result['omitted_reasons'] == ['无 CF 官方难度']


@pytest.mark.parametrize('center', [800, 1900, 3500])
def test_atcoder_quantile_uses_unclipped_center(center):
    from acmweb.difficulty_estimates import ATCODER_MODELS
    row = dict(id='atcoder:arc196_a', platform='atcoder', contest_id='arc196',
               atcoder_statistics_source=ATCODER_MODELS, atcoder_statistics_population=4421,
               atcoder_difficulty_percentile=.6)
    row['score_evidence'] = score(row, 1800, 1800, [center] * 110)
    result = display_estimate(row, {'rating': 1800})
    assert result['components'][1]['rating'] == center
    assert result['components'][1]['reference_count'] == 110
    assert result['weight_sum'] == 130
    assert result['omitted_reasons'] == ['题库尚无本题通过率样本']


@pytest.mark.parametrize('platform', ['luogu', 'nowcoder', 'atcoder'])
def test_sample_term_has_auditable_units_and_ignores_incomplete_data(platform):
    from acmweb.submission_statistics import AT_SOURCE, NC_SOURCE, statistics
    contest = 'abc300' if platform == 'atcoder' else 123
    if platform == 'luogu':
        raw = statistics(2000, accepted=400, source='https://www.luogu.com.cn/problem/list',
                         scope='all_time', count_kind='all_submissions')
    else:
        source = AT_SOURCE.format(contest=contest) if platform == 'atcoder' else NC_SOURCE
        raw = statistics(2000, attempted_people=800, accepted_people=400, source=source,
                         scope='contest', count_kind='all_contest_submissions')
        raw.update(contest_id=contest, standings_fixed=True)
    row = dict(platform=platform, contest_id=contest, submission_statistics=raw)
    row['score_evidence'] = score(row, 1800, 1800)
    result = display_estimate(row, {'rating': 1800})
    part = result['components'][1]
    assert part['numerator'] == 400 and part['population'] == (2000 if platform == 'luogu' else 800)
    assert result['weight_sum'] == 120
    if platform == 'atcoder':
        raw['standings_fixed'] = False
    else:
        raw['acceptance_rate'] = .001
    assert display_estimate(row, {'rating': 1800})['weight_sum'] == 100
