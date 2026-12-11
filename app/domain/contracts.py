PROFILE = {
    'title':'迭声译室·授权译例追问',
    'direction':'对话式译例检索与授权撤回失效',
    'summary':'纪录片字幕译制组在交稿时需要查找以前团队批准的术语决议及上下文。多客户译例有单独许可证和译文版次，追问只能继续引用可见的当前决议。未经授权时回落到公共写法建议或给出待确认状态。',
    'object':'字幕术语决议、译例授权受众与当前引用版次',
    'outcome':'带译者决议原文、经授权译例、时间码及追问引用证明的译写建议',
    'workflow':['译者提交本片目标术语和客户代码。','筛选当前授权范围并计算词项证据。','返回决议摘要、短译例及片段引用。','追问复核先前引用的原始版次。','客户撤销译例后，已发引用立即需重新检索。'],
}
RECORDS = [
    {'id':'TM-11','terms':['rough cut','assembly'],'note':'用粗剪强调尚待审片，避免暗示内容已锁定。','excerpt':'The rough cut is ready. / 粗剪版已备。','timecode':'00:02:18','revision':3,'consents':{'studio-A':['demo-viewer']},'approved':True,'public':False,'priority':8},
    {'id':'TM-22','terms':['rough cut','editing'],'note':'在公开词表中，rough cut 可译为初剪版。','excerpt':'Rough cut / 初剪版','timecode':'glossary:17','revision':1,'consents':{},'approved':True,'public':True,'priority':2},
    {'id':'TM-31','terms':['picture lock','editing'],'note':'Picture lock 表明画面已定稿，后续主要处理音轨。','excerpt':'Picture lock / 画面定稿','timecode':'glossary:18','revision':2,'consents':{},'approved':True,'public':True,'priority':3},
]
POLICY = {'edition':1,'aliases':{'roughcut':'rough cut','pic lock':'picture lock'},'max_results':3}
OTHER_POLICY = {**POLICY,'max_results':2}
DEMOS = [({'text':'rough cut','client':'studio-A'},'TM-11'),({'text':'picture lock','client':'studio-A'},'TM-31'),({'text':'roughcut','client':'studio-B'},'TM-22')]
COMMANDS = {'revoke_client':'撤回该客户对指定译例的授权并递增引用版次。','replace_decision':'审核新译法决议，保持授权受众围栏且递增引用版次。'}


WALKTHROUGH = {'dirty_status': 200, 'dirty_items': 0, 'expected_top': 'TM-22'}
