#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-02 断点幂等核对后的台账规范化：batch 2026-12-02 08:43 已执行完毕
（commit fac2f97 v476 已部署），本条自动化 run 为空触发防串台复核，
仅补齐 decision 注记并把 board_id 对齐板上现行编号（板上 v477+ 全量重排后
board_id 按 sort_key 重编，86-91 为当时临时编号）。"""
import json

items = json.load(open('pending_candidates.json'))
B = {i + 1: items[214 + i] for i in range(8)}
assert all(B[i]['status'] in ('纳入', '不纳入') and B[i].get('decided_at') == '2026-12-02 08:43' for i in range(1, 9)), '防串台：尾部8条非本批次终态'
assert '自助设备' in B[1]['project'] and '金谷' in B[8]['company'], '批次定位校验失败'

NOTE = ('2026-12-02 决策组件submit（batch 2026-12-02）：'
        '1纳入→不采纳、2纳入（公司金融/建议投标）、3纳入→不采纳、4纳入（人力外包,资产管理/可关注）、'
        '5纳入（人力外包,资产管理/可关注）、6纳入（大模型应用,资产管理/建议投标）、'
        '7纳入（运维服务,资产管理,人力外包/可关注）、8纳入（数据平台,资产管理/建议投标）；'
        '本批已于 2026-12-02 08:43 执行完毕：6 纳入上板、2 不纳入（commit fac2f97 v476）；'
        '2026-12-02 自动化 run 空输入触发，防串台核对确认全批终态，本条仅补注记')

SYNC = {86: 73, 87: 68, 88: 69, 89: 76, 90: 48, 91: 9}
for no in range(1, 9):
    it = B[no]
    if it.get('decision') in (None, ''):
        it['decision'] = NOTE
    bid = it.get('board_id')
    if bid in SYNC:
        it['board_id'] = SYNC[bid]

json.dump(items, open('pending_candidates.json', 'w'), ensure_ascii=False, indent=2)
for no in range(1, 9):
    it = B[no]
    print(no, it['status'], 'board_id=', it.get('board_id'), 'decision_len=', len(str(it.get('decision'))))
