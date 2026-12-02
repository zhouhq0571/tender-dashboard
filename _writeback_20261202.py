#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-02 决策回写：push_no 1-8 按裁决写回。
纳入（6）：2/4/5/6/7/8 → board_id 86-91；不纳入（2）：1/3。"""
import json

items = json.load(open('pending_candidates.json'))
B = {i + 1: items[214 + i] for i in range(8)}
assert all(B[i]['status'] == '待确认' for i in range(1, 9)), "防串台：已被处理"

ADOPT = {2: (['公司金融'], '建议投标', 86), 4: (['人力外包', '资产管理'], '可关注', 87),
         5: (['人力外包', '资产管理'], '可关注', 88), 6: (['大模型应用', '资产管理'], '建议投标', 89),
         7: (['运维服务', '资产管理', '人力外包'], '可关注', 90),
         8: (['数据平台', '资产管理'], '建议投标', 91)}
REJECT = {1: '', 3: ''}

for no, (tags, rec, bid) in ADOPT.items():
    it = B[no]
    it['status'] = '纳入'
    it['tags'] = tags
    it['suggestion'] = rec
    it['board_id'] = bid
    it['decided_at'] = '2026-12-02 08:43'
for no, note in REJECT.items():
    it = B[no]
    it['status'] = '不纳入'
    it['decided_at'] = '2026-12-02 08:43'

json.dump(items, open('pending_candidates.json', 'w'), ensure_ascii=False, indent=2)
from collections import Counter
print('回写完成：', dict(Counter(i.get('status') for i in items)))
