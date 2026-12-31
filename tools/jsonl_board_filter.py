#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-30 千里马 JSONL 批次 → 银信标讯通道送审过滤 v2（步骤2.5 口径）。
v1 复盘修正：①查改增量化——规范化标题互为子串且核心≥10字即判重（v1 前缀相等漏掉
京智柜面/银企对账2.0/徽银首轮/陕国投数安平台四个板上已有项）；②业务排除补词：
个贷/催收（信贷）、大数据平台（商业银行数据平台类）、容器管理（纯基础设施）、
UPS（机房硬件）、公有云资源（基础设施平台）；③招标单位一律 normalize_company 短称。
链路：include 行 → 过期/无截止剔除 → 机构范围闸（config.company_board_scope）→
业务排除 → 商业银行红线品类 → project_uid 去重 + parent_project 多包合并 → 板上/台账查重
→ 自动打 1-3 个建议标签 + 建议档 → 写 pending_candidates.json（status=待确认）。"""
import json, re, sys
from datetime import date
sys.path.insert(0, '.')
from config import company_board_scope, VALID_TAGS, normalize_company, is_bpo

import argparse
_ap = argparse.ArgumentParser()
_ap.add_argument('--jsonl', required=True)
_ap.add_argument('--date', required=True)
_a = _ap.parse_args()
TODAY = date(*map(int, _a.date.split('-')))
YESTERDAY = TODAY.fromordinal(TODAY.toordinal() - 1)

BIZ_EXCLUDE = ('信贷', '贷款', '放款', '授信', '贷后', '智慧信贷', '个贷', '催收',
               '支付系统', '清算系统', '银联',
               '办公', '家具', '物业', '保安', '食堂', '车辆', '礼品', '礼盒',
               '宣传', '新媒体', '视频制作', '直播',
               '核心系统', '核心改造', '核心换代', '核心业务系统', '总账',
               '服务器', '交换机', '笔记本电脑', '算力服务器', '存储设备', 'UPS',
               '数据库软件', '数据库维保', '数据库许可', '集中式数据库', '数据库产品',
               '数据中台', '数据仓库', '数据治理平台', '大数据平台',
               '容器平台', '容器管理', '云平台', '公有云', '算力资源池', '虚拟化平台', '虚拟化项目', '虚拟化',
               '域名解析', '防火墙', 'WAF', 'SDN', '网络设备', '探针', '骨干网络', '负载均衡', '机房', '视频会议')
REDLINE_COMMERCIAL_BANK = ('信贷', '反洗钱', '手机银行', '网银', '银行卡', '黑名单',
                           '资产负债', '核心系统', '核心业务系统', '总账', '支付', '清算', '银联', '个贷', '催收')

def norm(s):
    s = re.sub(r'[^0-9a-z\u4e00-\u9fff]', '', (s or '').lower())
    # 归一化比对用：剥年份与组织形式后缀（2026年/有限责任公司/股份有限公司 等常致子串断裂漏判重复）
    s = re.sub(r'20\d\d年', '', s)
    s = re.sub(r'(有限责任公司|股份有限公司|有限公司|股份公司)', '', s)
    return s

def parse_d(s):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s or '')
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None

def is_commercial_bank(org):
    return ('银行' in org or '农商' in org or '农信' in org or '信用社' in org) \
        and '理财' not in org and '信托' not in org and '金科' not in org and '金融科技' not in org

def propose_tags(org, name):
    t = []
    def add(x):
        if x not in t:
            t.append(x)
    cb = is_commercial_bank(org)
    if re.search('大模型|AI|智能体|知识图谱|NLP|人工智能|智能座席|智能助', name):
        add('大模型应用')
    if re.search('信创|国产化|国密|麒麟|XC改造|XC项目', name):
        add('信创')
    if re.search('数据平台|数据中台|数据湖|报表|数据质量|数据安全|数据管理', name):
        add('数据平台') if not cb else add('风控合规')
    if re.search('数据服务|数据引入|数据采购|行情数据|外部数据|数据接口|资讯终端|欠税信息', name):
        add('数据服务')
    if re.search('风险|合规|审计|监管|等保|安全|反欺诈|欺诈|测评', name):
        add('风控合规')
    if re.search('外包|驻场|人力', name):
        add('人力外包')
    if re.search('运维|维保|维护|延保|原厂服务', name):
        add('运维服务')
    if re.search('财富|理财销售|代销|投顾|双录|养老金|贵金属|私域|SCRM', name):
        add('财富管理')
    if '信托' in org or re.search('资产证券化|家族信托', name):
        add('资产服务信托')
    if re.search('托管', name):
        add('资产托管')
    if re.search('手机银行|微信银行|APP|网上银行|电子银行|渠道|柜面|智能设备|柜员机', name, re.I):
        add('渠道系统')
    if re.search('司库|财资|供应链|资金监管|收单|对账|支付|国结|速汇盈|电子凭证|电子印章', name):
        add('公司金融')
    if re.search('资金|同业|债券|外汇|金市|票据|货币发行|头寸', name) and '公司金融' not in t:
        add('金市/资金/同业')
    if ('理财' in org or '信托' in org or re.search('资管|估值|核算|TA|投资交易|清结算|产品管理|综合管理系统', name)) and '资产管理' not in t:
        add('资产管理')
    if re.search('基础软件|中间件', name) and not t:
        add('运维服务')
    if not t:
        add('其他')
    return t[:3]

def propose_rec(name, budget_wan, tags):
    if any(x in name for x in ('外包', '驻场', '人力')) or '人力外包' in tags or \
       ('运维服务' in tags and not re.search('系统建设|开发|升级|改造', name)):
        return '可关注'
    try:
        bw = float(budget_wan) if budget_wan not in (None, '', '-') else None
    except (ValueError, TypeError):
        bw = None
    if bw and bw > 1000:
        return '强烈建议投标'
    return '建议投标'

rows = [json.loads(l) for l in open(_a.jsonl, encoding='utf-8') if l.strip()]
drops = []

kept = []
for r in rows:
    if r.get('recommend') != 'include':
        drops.append((r['project'][:24], '上游 discard')); continue
    d = parse_d(r.get('bid_deadline'))
    if d is None:
        drops.append((r['project'][:24], '无截止日期')); continue
    if d < YESTERDAY:
        drops.append((r['project'][:24], f'已过期 {r["bid_deadline"]}')); continue
    org = normalize_company((r.get('org_raw') or '').strip())
    verdict, reason = company_board_scope(org)
    if verdict == 'block':
        drops.append((r['project'][:24], f'机构范围[{verdict}]: {org[:16]}')); continue
    # 2026-12-14 周老师钦定：warn（机构类型未确认）不再静默剔除，转送决策组件由周老师裁决，
    # 避免"新型机构漏板"（如绿色交易所类金融基础设施）。block 仍硬剔。
    r['_scope_warn'] = (verdict == 'warn', reason)
    proj_full = r['project'] + (r.get('parent_project') or '')
    hit = [k for k in BIZ_EXCLUDE if k in proj_full]
    if hit:
        drops.append((r['project'][:24], f'业务排除: {"、".join(hit[:2])}')); continue
    if is_bpo(proj_full):
        drops.append((r['project'][:24], 'BPO外包排除')); continue
    if is_commercial_bank(org):
        hit2 = [k for k in REDLINE_COMMERCIAL_BANK if k in proj_full]
        if hit2:
            drops.append((r['project'][:24], f'红线品类: {"、".join(hit2[:2])}')); continue
    kept.append(r)

# 归组：uid 去重 → parent 合并多包
by_uid = {}
for r in kept:
    by_uid.setdefault(r.get('project_uid') or r['source_url'], []).append(r)
merged = []
parents = {}
for g in by_uid.values():
    p = g[0].get('parent_project')
    if p:
        parents.setdefault(p, []).extend(g)
    else:
        merged.append(g)
for p, members in parents.items():
    merged.append(members)

# 板上/台账查重（规范化互为子串，核心≥10字）
html = open('index.html', encoding='utf-8').read()
board_projs = [p['project'] for p in json.loads(re.search(r'id="tender-data">(.*?)</script>', html, re.S).group(1))['projects']]
pending = json.load(open('pending_candidates.json'))
known = [norm(x) for x in board_projs + [i.get('project') or '' for i in pending]]

cands, seen = [], set()
for g in merged:
    base = max(g, key=lambda r: bool(r.get('contact') and r['contact'] != '公告未披露'))
    name = base['project'] if not base.get('parent_project') else base['parent_project']
    if len(g) > 1:
        name = name + f"（共{len(g)}个标包）"
    key = norm(name.replace(f"（共{len(g)}个标包）", '') if len(g) > 1 else name)
    if key in seen:
        continue
    dup = any((len(key) >= 10 and (key in k or k in key)) or (len(key) >= 10 and key[:15] == k[:15]) for k in known)
    if dup:
        drops.append((name[:24], '板上/台账已有')); continue
    seen.add(key)
    bws = []
    for r in g:
        if r.get('budget_wan') not in (None, '', '-'):
            try:
                bws.append(float(r['budget_wan']))
            except ValueError:
                pass
    budget = f"{round(sum(bws), 2)}万元" if bws else '-'
    dl = min((r['bid_deadline'] for r in g if r.get('bid_deadline')))
    org = normalize_company((base.get('org_raw') or '').strip())
    tags = propose_tags(org, name)
    rec = propose_rec(name, sum(bws) if bws else None, tags)
    cands.append({
        'company': org, 'project': name,
        'budget': budget, 'deadline': dl, 'method': {'招标公告': '公开招标', '征集公告': '供应商征集', '竞争性谈判公告': '竞争性谈判',
                    '磋商公告': '竞争性磋商', '询价公告': '询价采购', '比选公告': '比选采购',
                    '单一来源公告': '单一来源采购'}.get(base.get('notice_type'), '其他'),
        'contact': '-' if base.get('contact') in (None, '', '公告未披露') else base['contact'],
        'tags': '、'.join(tags), 'suggestion': rec,
        'url': base.get('source_url') or '', 'source': '千里马招标网',
        'status': '待确认', 'batch': _a.date, 'date': _a.date,
        'pkgs': len(g),
        # warn 机构带裁决说明进决策组件（周老师 2026-12-14 钦定）
        **({'note': f'机构范围待裁决：{base.get("_scope_warn")[1]}'} if base.get('_scope_warn') and base['_scope_warn'][0] else {}),
    })

# push_no 日内全局递增（2026-12-03 固化：同日内多批共享编号空间，防草稿/决策跨批串号）。
# 口径：date==本日；或 date 空但 decided_at/台账入库时间属于本日（cron 批 date 字段为 None 的兼容）
_day_max = 0
for _e in pending:
    _d = str(_e.get('date') or '')
    _da = str(_e.get('decided_at') or '')[:10]
    if _d == _a.date or (_d in ('', 'None') and _da == _a.date):
        if isinstance(_e.get('push_no'), int):
            _day_max = max(_day_max, _e['push_no'])
for i, c in enumerate(cands, _day_max + 1):
    c['push_no'] = i
pending.extend(cands)
json.dump(pending, open('pending_candidates.json', 'w'), ensure_ascii=False, indent=2)

from collections import Counter
print(f"raw {len(rows)} → 过闸 {len(kept)} 行 → 归组候选 {len(cands)} 条；剔除 {len(drops)}")
print('剔除原因分布:', dict(Counter(x[1].split(':')[0] for x in drops)))
json.dump({'candidates': cands, 'drops': drops}, open(f'monitor/jsonl_board_filter_{_a.date.replace(chr(45),"")}.json', 'w'), ensure_ascii=False, indent=1)
for c in cands:
    print(c['push_no'], '|', c['company'][:10], '|', c['project'][:36], '|', c['budget'], '|', c['deadline'], '|', c['tags'], '|', c['suggestion'])
