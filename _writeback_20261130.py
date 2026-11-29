#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-30 决策回写：push_no 1-10 按裁决写回 pending_candidates.json。
纳入（7）：2/3/4/6/7/8/10 → status=纳入（board_id 76-82）；不纳入（3）：1/5/9。"""
import json

items = json.load(open('pending_candidates.json'))
B = {i + 1: items[146 + i] for i in range(10)}
assert all(B[i]['status'] == '待确认' for i in range(1, 11)), "防串台：已被处理"

ADOPT = {2: (['资产管理'], '可关注', 76), 3: (['财富管理'], '建议投标', 77),
         4: (['公司金融'], '建议投标', 78), 6: (['财富管理', '资产服务信托'], '可关注', 79),
         7: (['数据平台', '资产管理'], '可关注', 80),
         8: (['大模型应用', '资产管理'], '建议投标', 81),
         10: (['大模型应用', '公司金融'], '建议投标', 82)}
REJECT = {1: '', 5: '', 9: ''}

for no, (tags, rec, bid) in ADOPT.items():
    it = B[no]
    it['status'] = '纳入'
    it['tags'] = tags
    it['suggestion'] = rec
    it['board_id'] = bid
    it['decided_at'] = '2026-11-30 07:46'
for no, note in REJECT.items():
    it = B[no]
    it['status'] = '不纳入'
    if note:
        it['note'] = note
    it['decided_at'] = '2026-11-30 07:46'

json.dump(items, open('pending_candidates.json', 'w'), ensure_ascii=False, indent=2)
from collections import Counter
c = Counter(i.get('status') for i in items)
print(f"回写完成：{dict(c)}")
