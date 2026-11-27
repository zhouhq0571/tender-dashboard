#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-27 decide.html 批次决策执行：push_no 1/2/3/4/7/8/9/10/11/12 上板（10 纳入），5/6/13 不纳入。
来源：周老师 09:39 指令「【候选决策 2026-11-27】…」。
数据：pending_candidates.json 动态取（URL/金额/截止），禁手填；金额万→万元归一。
防串台：13 条台账 status=待确认，首次执行；标签/建议按决策括注覆盖。
注意：push_no 8 徽银理财（二次）与板上首轮并行保留（既定先例）；push_no 10 驻场+人力外包，
决策明示「建议投标」，按用户裁决执行（覆盖自动降级档，报表留痕说明）。"""
import re, json, sys
sys.path.insert(0, '.')
from config import sort_key, VALID_TAGS, normalize_budget

def wan_yuan(b):
    b = (b or '-').strip()
    if b == '-':
        return '-', []
    if b.endswith('万') and '元' not in b:
        b = b + '元'
    sink = []
    nb = normalize_budget(b, sink)
    assert nb != '-', f"预算归一失败: {b}"
    return nb, sink

# 从 pending_candidates.json 动态取（编号 134~146 即 push_no 1~13，2026-11-27 批次）
items = json.load(open('pending_candidates.json'))
B = {it['push_no']: it for it in items[133:146]}
assert all(B[i]['status'] == '待确认' for i in range(1, 14)), "防串台：存在非待确认条目"
assert '共性数据处理系统' in B[1]['project'] and '财务管家' in B[11]['project'], "批次定位校验失败"

GEO = {93: ('华北', '北京'), 94: ('华北', '北京'), 95: ('华北', '北京'), 96: ('华北', '北京'),
       97: ('华东', '山东'), 98: ('华东', '安徽'), 99: ('华东', '江苏'),
       100: ('华北', '北京'), 101: ('华北', '北京'), 102: ('西北', '陕西')}

PLAN = [
 (93, 1, ['数据平台', '公司金融'], '👀 ★☆☆ 可关注'),
 (94, 2, ['公司金融'], '👀 ★☆☆ 可关注'),
 (95, 3, ['渠道系统', '公司金融'], '👀 ★☆☆ 可关注'),
 (96, 4, ['公司金融'], '👀 ★☆☆ 可关注'),
 (97, 7, ['公司金融'], '⭐ ★★☆ 建议投标'),
 (98, 8, ['资产管理'], '🔥 ★★★ 强烈建议投标'),
 (99, 9, ['资产管理'], '👀 ★☆☆ 可关注'),
 (100, 10, ['财富管理', '人力外包'], '⭐ ★★☆ 建议投标'),
 (101, 11, ['运维服务', '资产服务信托'], '👀 ★☆☆ 可关注'),
 (102, 12, ['运维服务', '资产管理', '人力外包'], '👀 ★☆☆ 可关注'),
]

NEW = []
for nid, push_no, tags, rec in PLAN:
    src = B[push_no]
    budget, note_sink = wan_yuan(src['budget'])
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
        'url': src['url'], 'source': src['source'], 'date': '2026-11-27',
    })

for n in NEW:
    for t in n['tags']:
        assert t in VALID_TAGS, f"非法标签: {t} (id {n['id']})"

html = open('index.html', encoding='utf-8').read()
m = re.search(r'(<script type="application/json" id="tender-data">)(.*?)(</script>)', html, re.S)
data = json.loads(m.group(2))
ps = data['projects']

cores = ['共性数据处理系统', '印鉴系统', '京智柜面业务系统', '银企对账系统2.0',
         '存量房资金监管系统', '统一清结算平台建设项目（二次）', '综合管理系统优化升级',
         '年金受托投资监督系统', '财务管家系统', '生产运维外包服务']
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
print(f"OK: 10 条新增（id 93~102），总条目 {data['total']}")
