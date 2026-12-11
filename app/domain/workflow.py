from .citations import citation_item, label, revision


def apply(command,payload,records,policy,context):
    key = label(payload.get('id'))
    row = next((row for row in records if row.get('id')==key),None)
    expected = revision(payload.get('revision'))
    if row is None or row.get('revision') != expected or row.get('approved') is not True:
        raise ValueError('译例已失效或版次变化')
    ticket = label(payload.get('review_ticket'))
    if command == 'revoke_client':
        client = label(payload.get('client'))
        consents = row.get('consents',{})
        if client not in consents or row.get('public') is True:
            raise ValueError('没有可撤回的专属授权')
        updated = {**row,'consents':{name: readers for name,readers in consents.items() if name != client},'revision':expected+1,'review_ticket':ticket}
    elif command == 'replace_decision':
        updated = {**row,'revision':expected+1,'review_ticket':ticket,
                   'note':payload.get('note'),'excerpt':payload.get('excerpt'),'timecode':payload.get('timecode')}
        citation_item(updated,[])
    else:
        raise ValueError('未知译例操作')
    return {'changes':[updated],'response':{'citation':{'id':key,'revision':updated['revision']},'review_ticket':ticket}}
