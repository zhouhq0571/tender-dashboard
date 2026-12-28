#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""快查开放平台 L0 采集脚本（2026-10-10 上线，官方 API 对接）

数据源：快查"招标中标公告筛选查询"（operation_get_yuqing_bidding_search_plus）
鉴权：open-authorization: Bearer <KUAICHA_API_KEY>（Key 存 .kc_apikey，600 权限，已 gitignore）
口径：type=招标、近3天（周一近4天由调用方控制 window_days 参数）、报名未截止、
     机构正向词（银行/信托/理财等）+ IT 业务正向词 + 复用 ql_subscribe_fetch 排除词表
输出：monitor/new_items_kc_YYYYMMDD_HHMM.json（与监控器同 schema，走 dedup_filter 同一流程）
额度纪律：每日查询组数 ≤6 组（每组 1 次 API 调用），额度异常时降组并写入汇报。
"""
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ql_subscribe_fetch import TITLE_EXCLUDE

BASE = Path(__file__).resolve().parent.parent
KEY_FILE = BASE / ".kc_apikey"
OUT_DIR = BASE / "monitor"
GATEWAY = "https://bizveris.kuaicha365.com"
TOOL_ID = "operation_get_yuqing_bidding_search_plus"

ORG_POS = re.compile(
    r"银行|信托|理财|农商|农信|农商行|信用社|邮储|工行|农行|中行|建行|交行|"
    r"招商|中信|光大|华夏|民生|兴业|浦发|广发|平安|浙商|渤海|恒丰|北京银行|"
    r"上海银行|南京银行|宁波银行|江苏银行|杭州银行|中原|齐鲁|河北|徽商|长沙|"
    r"成都|重庆银行|贵阳|云南|甘肃|青海|宁夏|新疆|内蒙古|吉林|黑龙江|辽宁|"
    r"大连|青岛|厦门|苏州|无锡|台州|温州|嘉兴|湖州|绍兴|金华|潍坊|威海|"
    r"日照|临沂|德州|烟台|济宁|泰安|枣庄|东营|滨州|聊城|菏泽")
IT_POS = re.compile(
    r"数据|数据库|系统|平台|软件|智能|大模型|AI|信创|开发|测试|外包|云|"
    r"中台|监管|报送|风控|估值|TA|直销|渠道|营销|投顾|托管|财富|资管|理财|"
    r"支付|接口|运维|安全|科技")
STAGE_DROP = re.compile(r"结果公示|结果公告|中标|成交公告|废标|流标|终止|更正|变更|候选人|合同公告")

# 每日查询组（title 关键词 × 机构词由预筛承担，控制 API 调用次数）
QUERY_GROUPS = [
    {"title": "数据", "tender_names": "银行"},
    {"title": "大模型", "tender_names": "银行"},
    {"title": "信创", "tender_names": "银行"},
    # 2026-11-09 恢复至6组（周老师立规：每日候选≥10条；标准API独立额度）。
    # 智能体/财富两组经 11-09 全面搜集实证有效（智能体×银行 keep6、财富×银行 keep1）；
    # 托管组补资产托管线召回。
    {"title": "智能体", "tender_names": "银行"},
    {"title": "财富", "tender_names": "银行"},
    {"title": "托管", "tender_names": "银行"},
    # 2026-11-10 递归迭代实证新增：title 置空（API 对 title 是 AND 过滤，置空即只按机构词召回；
    # 快查对"理财有限责任公司/信托公司"机构词匹配良好——11-10 实测空title×理财子命中8条全为理财子
    # 高价值标讯，覆盖原盲区）。这两组是理财子/信托零召回缺口的结构性补网。
    {"title": "", "tender_names": "理财有限责任公司"},
    {"title": "", "tender_names": "信托公司"},
]
# 2026-10-10 晚额度止血：账户 MCP 与 Skill 池仅剩 137 次，6组→3组（月耗约66次）。
# 迁移标准 API（独立额度）后恢复 6 组。
# 2026-11-09：已由周老师立规恢复 6 组（见上注释）。


def api_call(payload):
    key = KEY_FILE.read_text().strip()
    req = urllib.request.Request(
        f"{GATEWAY}/api_route/gateway/{TOOL_ID}",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "open-authorization": f"Bearer {key}",
            # 2026-12-28 根治：openresty WAF 封 Python-urllib 默认 UA 致 403（曾被误报为额度耗尽）
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        },
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def prescreen(title, buyer):
    if STAGE_DROP.search(title):
        return False
    if not ORG_POS.search(buyer or ''):
        return False
    if not IT_POS.search(title):
        return False
    for kw in TITLE_EXCLUDE:
        if kw in title:
            return False
    return True


def main(window_days=3):
    run_at = datetime.now().strftime('%Y%m%d_%H%M')
    out_path = OUT_DIR / f"new_items_kc_{run_at}.json"
    now = int(time.time())
    start = now - window_days * 86400
    result = {"run_at": run_at, "sources": [], "new_items": []}
    seen = set()
    for g in QUERY_GROUPS:
        payload = {
            "type": "招标",
            "pub_time": start,
            "pub_time_1": now,
            "registration_deadline_time": now,
            "page": 1,
            "page_size": 50,
            "orders": "pub_time desc",
        }
        payload.update({k: v for k, v in g.items() if v})
        name = f"快查-{g.get('title','')}×{g.get('tender_names','')}"
        status, total, kept = "ok", 0, 0
        try:
            r = api_call(payload)
            items = (r.get('data') or {}).get('list') or r.get('list') or []
            if isinstance(items, dict):
                items = items.get('list') or []
            total = len(items)
            em = re.compile(r'<[^>]+>')
            for it in items:
                title = em.sub('', str(it.get('title') or it.get('notice_title') or ''))
                hl = it.get('highlight') or {}
                buyer = ''
                if isinstance(hl.get('tender_names'), list) and hl['tender_names']:
                    buyer = em.sub('', str(hl['tender_names'][0]))
                if not buyer:
                    buyer = str(it.get('tender_names') or it.get('tender_name') or '')
                if not title or title in seen:
                    continue
                if not prescreen(title, buyer):
                    continue
                seen.add(title)
                kept += 1
                # 2026-10-30 规则：快查 API 无 url 字段，用 url_id 拼真实详情页链接
                # （/outer/tender-bid/project-process?urlId=xxx，已验证未登录可渲染项目信息），
                # 禁止再落首页占位（曾致看板 8 条 URL 重复且不可点）。
                url_id = it.get('url_id') or it.get('key') or ''
                detail_url = (it.get('url') or it.get('notice_url') or
                              (f"https://www.kuaicha365.com/outer/tender-bid/project-process"
                               f"?urlId={url_id}&type=AllBeacon" if url_id else ""))
                # 代理机构兜底（规则 O-联系方式：快查来源至少填 enterprise_info 代理机构名）
                contact = ''
                ei = it.get('enterprise_info') or []
                if isinstance(ei, list):
                    for ent in ei:
                        if ent.get('subject_identity') == '代理机构' and ent.get('org_name'):
                            contact = '代理 ' + str(ent['org_name'])[:40]
                            break
                result["new_items"].append({
                    "title": f"{title}（{buyer}）" if buyer and buyer not in title else title,
                    "date": datetime.fromtimestamp(
                        it.get('pub_time') or it.get('index_time') or now
                    ).strftime('%Y-%m-%d'),
                    "deadline": datetime.fromtimestamp(it.get('registration_deadline_time') or now).strftime('%Y-%m-%d') if it.get('registration_deadline_time') else "",
                    "url": detail_url,
                    "contact": contact,
                    "source": "快查",
                })
        except Exception as e:
            import urllib.error
            if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                status = f"http_403_forbidden: WAF网关拒绝（非额度耗尽），已熔断停止后续组: {str(e)[:50]}"
            else:
                status = f"error: {str(e)[:80]}"
        result["sources"].append({"name": name, "mode": "api",
                                  "status": status, "total_items": total,
                                  "new_count": kept})
        if status.startswith("http_403"):
            break  # 403 熔断：不连打剩余查询组，防加重 WAF 封禁
        time.sleep(1)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"saved {out_path}")
    for s in result["sources"]:
        print(f"  {s['name']}: {s['status']} 命中{s['total_items']} keep{s['new_count']}")
    for it in result["new_items"][:15]:
        print(" KEEP:", it['title'][:60], '|', it['deadline'])
    # 全组失败必须非零退出，防 sweep 误报 "ok kept=0"（12-25~12-28 误报"额度异常"根因）
    if result["sources"] and all(s["status"] != "ok" for s in result["sources"]):
        print("ALL_KC_GROUPS_FAILED")
        sys.exit(2)


if __name__ == '__main__':
    wd = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    main(wd)
