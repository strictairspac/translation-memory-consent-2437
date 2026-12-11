import re
import unicodedata
from dataclasses import dataclass

ALIAS_CHAIN_LIMIT = 32


def words(text, maximum=300):
    if not isinstance(text,str) or not len(text.strip()) <= maximum:
        raise ValueError('文本格式无效')
    return tuple(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold()))


def canonical_phrase(text):
    """Canonical dictionary key: NFKC + case-fold + token join, so alias
    matching is insensitive to case, hyphen/space and Unicode normalization."""
    return ' '.join(words(text))


def alias_index(aliases):
    normalized = {}
    if isinstance(aliases, dict):
        for key, target in aliases.items():
            if isinstance(key, str) and isinstance(target, str):
                try:
                    normalized[canonical_phrase(key)] = canonical_phrase(target)
                except ValueError:
                    continue
    return normalized


@dataclass(frozen=True)
class TermResolution:
    raw: tuple
    chain: tuple           # canonical phrases followed along the alias graph
    phrase_tokens: tuple   # engine token tuples for every chain phrase
    terminal: tuple        # tokens of the final resolved phrase
    cyclic: bool


def resolve_terms(text, policy):
    """Resolve a queried surface through the current word list.

    The alias graph is the published dictionary version: old abbreviations and
    marks point at their current designation.  A cycle (甲↔乙) is a dictionary
    entry with no terminal signed term and is reported as ``cyclic`` so callers
    can refuse to cite same-named unrelated examples.
    """
    if not isinstance(policy, dict):
        raise ValueError('词表不可用')
    aliases = policy.get('aliases')
    if not isinstance(aliases, dict):
        raise ValueError('词表不可用')
    raw = words(text)
    start = ' '.join(raw)
    mapping = alias_index(aliases)
    chain = [start]
    seen = {start}
    current = start
    cyclic = False
    for _ in range(ALIAS_CHAIN_LIMIT):
        nxt = mapping.get(current)
        if nxt is None:
            break
        if nxt in seen:
            cyclic = True
            chain.append(nxt)
            break
        seen.add(nxt)
        chain.append(nxt)
        current = nxt
    phrase_tokens = tuple(tuple(words(phrase)) for phrase in chain)
    terminal = phrase_tokens[-1] if phrase_tokens else raw
    return TermResolution(raw=raw, chain=tuple(chain), phrase_tokens=phrase_tokens,
                          terminal=terminal, cyclic=cyclic)


def label(value):
    if not isinstance(value, str) or not value or len(value)>80 or not all(c.isalnum() or c in '-_.' for c in value):
        raise ValueError('客户或引用标识无效')
    return value


def revision(value):
    if type(value) is not int or value < 1:
        raise ValueError('引用版次无效')
    return value


def visible(row, client, actor):
    if row.get('approved') is not True:
        return False
    if row.get('public') is True:
        return True
    consents = row.get('consents')
    if not isinstance(consents,dict):
        return False
    readers = consents.get(client)
    return isinstance(readers,list) and actor in readers


@dataclass(frozen=True)
class Citation:
    key: str
    revision: int

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw,dict):
            raise ValueError('引用须同时含编号和版次')
        return cls(label(raw.get('id')), revision(raw.get('revision')))


def expanded_terms(text, policy):
    return resolve_terms(text, policy).terminal


def score(query_words,row):
    terms = row.get('terms')
    if not isinstance(terms,list) or not terms:
        raise ValueError('缺少检索词项')
    matches = []
    wanted = set(query_words)
    exact = 0
    for term in terms:
        tokens = words(term)
        common = wanted.intersection(tokens)
        if not common:
            continue
        matches.extend(common)
        if tuple(query_words) == tokens:
            exact = 1
    unique = sorted(set(matches))
    priority = row.get('priority',0)
    if type(priority) is not int or not 0 <= priority <= 10:
        raise ValueError('决议优先级无效')
    return (exact,len(unique),priority), unique


def rank_resolution(resolution, row):
    """Rank one decision record against a resolved query.

    The queried surface (the old abbreviation / the mark on the shooting
    list) is binding identity: a record whose term equals that surface is the
    sheet for this entry.  The alias target supplies the current meaning
    evidence (e.g. several marks share 粗剪), so the specific signed sheet
    beats another mark's sheet and beats same-named public examples that only
    share the surface.  Higher tuple values rank first.
    """
    terms = row.get('terms')
    if not isinstance(terms, list) or not terms:
        raise ValueError('缺少检索词项')
    priority = row.get('priority', 0)
    if type(priority) is not int or not 0 <= priority <= 10:
        raise ValueError('决议优先级无效')
    raw_tuple = tuple(resolution.raw)
    terminal_tuple = tuple(resolution.terminal)
    phrase_tuples = [tuple(tokens) for tokens in resolution.phrase_tokens]
    raw_set = set(raw_tuple)
    terminal_set = set(terminal_tuple)
    chain_sets = [set(tokens) for tokens in phrase_tuples]
    raw_exact = 0
    terminal_exact = 0
    chain_exact = 0
    matched = set()
    for term in terms:
        tokens = words(term)
        token_set = set(tokens)
        if raw_tuple == tokens:
            raw_exact = 1
        if terminal_tuple == tokens:
            terminal_exact = 1
        if any(phrase == tokens for phrase in phrase_tuples):
            chain_exact = 1
        common_raw = raw_set & token_set
        common_terminal = terminal_set & token_set
        if common_raw:
            matched.update(common_raw)
        if common_terminal:
            matched.update(common_terminal)
        for phrase_set in chain_sets:
            matched.update(phrase_set & token_set)
    if not matched:
        return (0, 0, 0, 0, priority), []
    rank = (raw_exact, terminal_exact, chain_exact, len(matched), priority)
    return rank, sorted(matched)


def citation_item(row, matched):
    key = label(row['id'])
    version = revision(row.get('revision'))
    for field in ('note','excerpt','timecode'):
        if not isinstance(row.get(field),str) or not row[field].strip() or len(row[field])>400:
            raise ValueError('引用缺少完整批准内容')
    return {'id':key,'note':row['note'],'excerpt':row['excerpt'],'timecode':row['timecode'],
            'citation':{'id':key,'revision':version},'matched_terms':matched}
