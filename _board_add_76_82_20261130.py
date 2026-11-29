#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-30 decide.html 批次决策执行：push_no 2/3/4/6/7/8/10 上板（7 纳入），1/5/9 不纳入。
来源：周老师 07:46 指令「【候选决策 2026-11-30】…」。
数据：pending_candidates.json 动态取（URL/金额/截止），禁手填；均为预算未披露（-）。
防串台：10 条台账 status=待确认，2026-11-30 批次，首次执行；标签/建议按决策括注覆盖。
说明：push_no 6 为运营外包无明示建议，按强制降级落可关注；push_no 10 为 11-28 公众号线索，
经管线入库本批，保持候选建议投标（决策未改建议）。"""
import re, json, sys
sys.path.insert(0, '.')
from config import sort_key, VALID_TAGS, normalize_budget

items = json.load(open('pending_candidates.json'))
B = {it['push_no']: it for it in items[146:156]}
assert all(B[i]['status'] == '待确认' for i in range(1, 11)), "防串台：存在非待确认条目"
assert '知识图谱' in B[1]['project'] and '智能助报' in B[10]['project'], "批次定位校验失败"

GEO = {76: ('华北', '北京'), 77: ('华北', '北京'), 78: ('华北', '北京'),
       79: ('华北', '北京'), 80: ('西北', '陕西'), 81: ('华北', '北京'), 82: ('华东', '安徽')}

PLAN = [
 (76, 2, ['资产管理'], '👀 ★☆☆ 可关注'),
 (77, 3, ['财富管理'], '⭐ ★★☆ 建议投标'),
 (78, 4, ['公司金融'], '⭐ ★★☆ 建议投标'),
 (79, 6, ['财富管理', '资产服务信托'], '👀 ★☆☆ 可关注'),
 (80, 7, ['数据平台', '资产管理'], '👀 ★☆☆ 可关注'),
 (81, 8, ['大模型应用', '资产管理'], '⭐ ★★☆ 建议投标'),
 (82, 10, ['大模型应用', '公司金融'], '⭐ ★★☆ 建议投标'),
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
        'url': src['url'], 'source': src['source'], 'date': '2026-11-30',
    })

for n in NEW:
    for t in n['tags']:
        assert t in VALID_TAGS, f"非法标签: {t} (id {n['id']})"

html = open('index.html', encoding='utf-8').read()
m = re.search(r'(<script type="application/json" id="tender-data">)(.*?)(</script>)', html, re.S)
data = json.loads(m.group(2))
ps = data['projects']

cores = ['资管综合行政业务系统', '贵金属类应用系统', '智慧医院"及新院区建设',
         '债务重组及其他服务信托运营外包', '新一代数据安全管理平台',
         '智能辅助评审', '智能助报场景']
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
print(f"OK: 7 条新增（id 76~82），总条目 {data['total']}")
