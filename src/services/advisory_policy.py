"""An additional service/adoption gate; preserves the original adviser and budget."""
from copy import deepcopy
import re

_JUDGMENT = re.compile('违法|无效|应当承担')


def guard_advice(advice):
    """Reject judgment terms in opinions, never in quoted original evidence.

    The original protocol gate rejects some definitive sentence patterns, but
    does not reject every bare occurrence. This separate downstream gate also
    applies when a stored result is offered for adoption. It makes no requests.
    """
    if not isinstance(advice, dict) or advice.get('status') != 'success':
        return advice
    suggestions = advice.get('suggestions') or []
    rejected = [item for item in suggestions if isinstance(item, dict)
                and _JUDGMENT.search(str(item.get('opinion') or ''))]
    if not rejected:
        return advice
    result = deepcopy(advice)
    result['post_validation'] = {'version': 1, 'status': 'rejected', 'original_status': advice['status'],
        'original_successful_calls': advice.get('successful_calls'), 'rejected_suggestion_count': len(rejected)}
    result.update(status='failed', suggestions=[], successful_calls=0, failure_code='judgment_word_rejected',
        mode_label='真实离线规则结果（建议未通过定性词关卡）',
        fallback_reason='建议结论含定性措辞，整份建议未接收；规则结果保留，交人工核对。')
    result['call_count_meaning'] = (str(advice.get('call_count_meaning') or '')
        + ' successful_calls追加计入服务层关卡；原始计数保留于post_validation，调用尝试、供应商响应及预算账本不变。')
    return result
