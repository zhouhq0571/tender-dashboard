#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-27 决策回写：push_no 1-13 按裁决写回 pending_candidates.json。
纳入（10）：1/2/3/4/7/8/9/10/11/12 → status=纳入（标签/建议按决策括注，board_id 93-102）；
不纳入（3）：5/6/13 → status=不纳入（6 记 note=可关注）。"""
import json

items = json.load(open('pending_candidates.json'))
B = {i + 1: items[133 + i] for i in range(13)}
assert all(B[i]['status'] == '待确认' for i in range(1, 14)), "防串台：已被处理"

ADOPT = {1: (['数据平台', '公司金融'], '可关注', 93), 2: (['公司金融'], '可关注', 94),
         3: (['渠道系统', '公司金融'], '可关注', 95), 4: (['公司金融'], '可关注', 96),
         7: (['公司金融'], '建议投标', 97), 8: (['资产管理'], '强烈建议投标', 98),
         9: (['资产管理'], '可关注', 99), 10: (['财富管理', '人力外包'], '建议投标', 100),
         11: (['运维服务', '资产服务信托'], '可关注', 101),
         12: (['运维服务', '资产管理', '人力外包'], '可关注', 102)}
REJECT = {5: '', 6: '决策括注：可关注', 13: ''}

for no, (tags, rec, bid) in ADOPT.items():
    it = B[no]
    it['status'] = '纳入'
    it['tags'] = tags
    it['suggestion'] = rec
    it['board_id'] = bid
    it['decided_at'] = '2026-11-27 09:39'
for no, note in REJECT.items():
    it = B[no]
    it['status'] = '不纳入'
    if note:
        it['note'] = note
    it['decided_at'] = '2026-11-27 09:39'

json.dump(items, open('pending_candidates.json', 'w'), ensure_ascii=False, indent=2)
n_ok = sum(1 for i in items if i.get('status') == '纳入')
n_no = sum(1 for i in items if i.get('status') == '不纳入')
n_wait = sum(1 for i in items if i.get('status') == '待确认')
print(f"回写完成：纳入 {n_ok} / 不纳入 {n_no} / 待确认 {n_wait}")
