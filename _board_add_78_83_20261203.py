#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-03 标讯晨报·决策一体 批次决策执行：push_no 1/2/3/4/5/6 上板（6 纳入），7 不纳入。
来源：automation_36a68632 widget_8fb97907 submit 触发。
数据：pending_candidates.json 动态取（URL/金额/截止，索引 222:229）；标签/建议按决策覆盖。
联系方式：2026-12-03 本次执行经 FetchURL 逐条抓取快查详情页/北京银行原公告取回（降级链第 1 跳即成）。"""
import re, json, sys
sys.path.insert(0, '.')
from config import sort_key, VALID_TAGS, normalize_budget

items = json.load(open('pending_candidates.json'))
B = {it['push_no']: it for it in items[222:229]}
assert len(B) == 7 and all(B[i]['status'] == '待确认' for i in range(1, 8)), "防串台：存在非待确认条目"
assert '建设银行新疆' in B[1]['company'] and '北京银行' in B[7]['company'], "批次定位校验失败"

GEO = {78: ('西北', '新疆'), 79: ('华东', '山东'), 80: ('华北', '北京'),
       81: ('华北', '北京'), 82: ('华北', '北京'), 83: ('华北', '北京')}

# 联系方式：本次执行 FetchURL 抓快查详情/原公告取回（代理机构名+电话至少一项，真实）
CONTACT = {
    78: '代理 大华中天项目管理顾问有限公司；电话 0991-5990717',
    79: '代理 青岛一诺项目咨询管理有限公司；电话 0532-81758907',
    80: '代理 中宝招标(北京)有限公司；电话 010-86620404',
    81: '电话 15383888290（招标单位，国投电子采购平台直采无代理）',
    82: '代理 中化商务有限公司；电话 13501126634',
    83: '代理 中化商务有限公司；电话 13501126634',
}

PLAN = [
 (78, 1, ['公司金融'], '👀 ★☆☆ 可关注'),
 (79, 2, ['公司金融'], '👀 ★☆☆ 可关注'),
 (80, 3, ['资产管理', '风控合规'], '⭐ ★★☆ 建议投标'),
 (81, 4, ['信创', '资产管理', '数据平台'], '👀 ★☆☆ 可关注'),
 (82, 5, ['数据平台', '资产管理'], '👀 ★☆☆ 可关注'),
 (83, 6, ['信创', '资产管理'], '👀 ★☆☆ 可关注'),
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
        'method': src['method'], 'contact': CONTACT[nid],
        'region': region, 'province': province, 'tags': tags, 'rec': rec,
        'url': src['url'], 'source': src['source'], 'date': '2026-12-03',
    })

for n in NEW:
    for t in n['tags']:
        assert t in VALID_TAGS, f"非法标签: {t} (id {n['id']})"

html = open('index.html', encoding='utf-8').read()
m = re.search(r'(<script type="application/json" id="tender-data">)(.*?)(</script>)', html, re.S)
data = json.loads(m.group(2))
ps = data['projects']

cores = ['资金管理系统项目', '青医银医综合收费管理系统', '信息披露系统建设项目',
         '大数据集群信创部署及巡检技术服务', '数据实时同步链路采购', '信创分布式缓存软件采购']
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
print(f"OK: 6 条新增（id 78~83），总条目 {data['total']}")
