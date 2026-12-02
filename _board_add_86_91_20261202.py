#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-02 decide.html 批次决策执行：push_no 2/4/5/6/7/8 上板（6 纳入），1/3 不纳入。
来源：周老师 08:43 指令「【候选决策 2026-12-02】…」。
数据：pending_candidates.json 动态取（URL/金额/截止），预算万→万元归一；标签/建议按决策括注覆盖。"""
import re, json, sys
sys.path.insert(0, '.')
from config import sort_key, VALID_TAGS, normalize_budget

items = json.load(open('pending_candidates.json'))
B = {it['push_no']: it for it in items[214:222]}
assert all(B[i]['status'] == '待确认' for i in range(1, 9)), "防串台：存在非待确认条目"
assert '自助设备' in B[1]['project'] and '金谷' in B[8]['company'], "批次定位校验失败"

GEO = {86: ('西南', '四川'), 87: ('华东', '上海'), 88: ('华东', '上海'),
       89: ('西南', '西藏'), 90: ('华东', '江苏'), 91: ('华北', '北京')}

PLAN = [
 (86, 2, ['公司金融'], '⭐ ★★☆ 建议投标'),
 (87, 4, ['人力外包', '资产管理'], '👀 ★☆☆ 可关注'),
 (88, 5, ['人力外包', '资产管理'], '👀 ★☆☆ 可关注'),
 (89, 6, ['大模型应用', '资产管理'], '⭐ ★★☆ 建议投标'),
 (90, 7, ['运维服务', '资产管理', '人力外包'], '👀 ★☆☆ 可关注'),
 (91, 8, ['数据平台', '资产管理'], '⭐ ★★☆ 建议投标'),
]

NEW = []
for nid, push_no, tags, rec in PLAN:
    src = B[push_no]
    budget, note_sink = '-', []
    if src['budget'] and src['budget'] != '-':
        b = src['budget'] + ('元' if src['budget'].endswith('万') else '')
        sink = []
        nb = normalize_budget(b, sink)
        assert nb != '-', f"预算归一失败: {src['budget']}"
        budget, note_sink = nb, sink
    overview = (f"{src['company']}{src['project']}{src['method']}，"
                f"预算{'未披露' if budget == '-' else budget}；"
                f"截止{src['deadline']}。采购内容：{src['project']}。"
                + (f"（{';'.join(note_sink)}）" if note_sink else ''))
    region, province = GEO[nid]
    NEW.append({
        'id': nid, 'company': src['company'], 'project': src['project'],
        'overview': overview, 'budget': budget, 'deadline': src['deadline'],
        'method': src['method'], 'contact': (src.get('contact') or '').strip() or '-',
        'region': region, 'province': province, 'tags': tags, 'rec': rec,
        'url': src['url'], 'source': src['source'], 'date': '2026-12-02',
    })

for n in NEW:
    for t in n['tags']:
        assert t in VALID_TAGS, f"非法标签: {t} (id {n['id']})"

html = open('index.html', encoding='utf-8').read()
m = re.search(r'(<script type="application/json" id="tender-data">)(.*?)(</script>)', html, re.S)
data = json.loads(m.group(2))
ps = data['projects']

cores = ['资金监管开发项目外包开发', '通用研发资源池项目-测试服务', '通用研发资源池项目-开发服务',
         '运营监控智能体建设', '运维工程师驻场外包', '数据安全管控运营平台']
for core in cores:
    assert not any(core in p['project'] for p in ps), f"板上已有 {core}，禁止重复上板"
assert all(n['url'] not in p.get('url', '') for p in ps for n in NEW), "url 重复"
assert all(n['id'] not in {p['id'] for p in ps} for n in NEW), "id 冲突"

ps.extend(NEW)
ps.sort(key=sort_key)
data['total'] = len(ps)

new_block = m.group(1) + '\n' + json.dumps(data, ensure_ascii=False, indent=2) + '\n' + m.group(3)
out = html[:m.start()] + new_block + html[m.end():]
open('index.html', 'w', encoding='utf-8').write(out)
print(f"OK: 6 条新增（id 86~91），总条目 {data['total']}")
