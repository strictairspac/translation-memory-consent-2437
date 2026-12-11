import re
import unicodedata
from dataclasses import dataclass


def words(text, maximum=300):
    if not isinstance(text,str) or not len(text.strip()) <= maximum:
        raise ValueError('文本格式无效')
    return tuple(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold()))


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
    tokens = words(text)
    aliases = policy.get('aliases')
    if not isinstance(aliases,dict):
        raise ValueError('词表不可用')
    normalized = ' '.join(tokens)
    return words(aliases.get(normalized, normalized))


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


def citation_item(row, matched):
    key = label(row['id'])
    version = revision(row.get('revision'))
    for field in ('note','excerpt','timecode'):
        if not isinstance(row.get(field),str) or not row[field].strip() or len(row[field])>400:
            raise ValueError('引用缺少完整批准内容')
    return {'id':key,'note':row['note'],'excerpt':row['excerpt'],'timecode':row['timecode'],
            'citation':{'id':key,'revision':version},'matched_terms':matched}
