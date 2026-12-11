from .citations import Citation, citation_item, label, rank_resolution, resolve_terms, visible


def evaluate(query, records, policy, context):
    client = label(query.get('client'))
    text = query.get('text', '')
    actor = context['actor']
    anchor = query.get('followup')
    if anchor is not None:
        reference = Citation.parse(anchor)
        row = next((row for row in records if row.get('id') == reference.key), None)
        if row is None or not visible(row, client, actor) or row.get('revision') != reference.revision:
            return {'items': [], 'status': 'citation-invalid', 'response': '引用不可继续使用，请重新检索。'}
        try:
            item = citation_item(row, [])
        except (KeyError, ValueError, TypeError):
            return {'items': [], 'status': 'citation-invalid', 'response': '引用不可继续使用，请重新检索。'}
        return {'items': [item], 'status': 'followup', 'response': item['note']}
    resolution = resolve_terms(text, policy)
    if not resolution.raw:
        return {'items': [], 'status': 'need-term', 'response': '请输入待核术语。'}
    edition = policy.get('edition')
    # A dictionary cycle (marks pointing at each other with no signed terminal
    # term) never falls back to same-named public examples for another crew.
    if resolution.cyclic:
        return {'items': [], 'status': 'no-approved-example',
                'response': '词表中的记号互相指向对方，当前没有签定的译例。', 'edition': edition}
    candidates = []
    for row in records:
        if not visible(row, client, actor):
            continue
        try:
            ranking, matched = rank_resolution(resolution, row)
            if matched:
                candidates.append((ranking, citation_item(row, matched)))
        except (KeyError, TypeError, ValueError):
            continue
    maximum = policy.get('max_results', 3)
    if type(maximum) is not int or not 1 <= maximum <= 12:
        raise ValueError('候选上限无效')
    candidates.sort(key=lambda entry: (tuple(-value for value in entry[0]), entry[1]['id']))
    items = [item for _, item in candidates[:maximum]]
    return {'items': items, 'status': 'grounded' if items else 'no-approved-example',
            'response': items[0]['note'] if items else '当前没有可核用的译例。', 'edition': edition}
