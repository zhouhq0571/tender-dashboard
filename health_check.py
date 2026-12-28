#!/usr/bin/env python3
"""
招标看板 - 全面健康自检脚本
运行环境：Daimon 托管 Python 运行时
建议频率：每周一次（或每月一次）
触发方式：手动执行，或设为 cron 任务（每周一 9:00）

修改记录：
  2026-07-11: 统一从 config.py 导入常量，避免分散定义导致不一致
"""

import json, re, os, sys
from datetime import datetime, date, timedelta

# ========== 从统一配置导入 ==========
from config import (
    REC_PRIORITY, REGION_ORDER, PROVINCE_ORDER,
    VALID_TAGS, VALID_METHODS, VALID_REGIONS, VALID_PROVINCES,
    HTML_PATH, SKILL_PATH, sort_key
)

def parse_html():
    with open(HTML_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    match = re.search(r'<script type="application/json" id="tender-data">(.*?)</script>', content, re.DOTALL)
    if not match:
        return None, content
    return json.loads(match.group(1)), content

def check_sorting(data):
    """检查排序是否正确（使用 config.py 中的统一排序键）"""
    projects = data['projects']
    sorted_projects = sorted(projects, key=sort_key)
    is_sorted = all(sort_key(projects[i]) <= sort_key(projects[i+1]) for i in range(len(projects)-1))
    return {
        'check': '排序规则',
        'status': 'PASS' if is_sorted else 'FAIL',
        'detail': f'{len(projects)} 个项目，排序{"正确" if is_sorted else "错误"}'
    }

def check_duplicates(data):
    """检查重复项目"""
    seen = {}
    duplicates = []
    for p in data['projects']:
        # Use longer matching (25 chars) to avoid false positives for sub-packages
        key = p.get('company', '') + '|' + p.get('project', '')[:25]
        if key in seen:
            duplicates.append(f"{p.get('company', '')} - {p.get('project', '')[:30]} (id {seen[key]} vs {p.get('id', '?')})")
        seen[key] = p.get('id', '?')
    return {
        'check': '重复项目',
        'status': 'PASS' if not duplicates else 'WARN',
        'detail': '无重复' if not duplicates else f'发现 {len(duplicates)} 个重复: {duplicates[:3]}'
    }

def check_total_field(data):
    """total 字段与实际项目数一致性（2026-11-26 固化：cron v454 删 5 条后 total 字段未跟随，
    封面统计与表格行数双失真——#8 同型，字段层检查，渲染硬闸的上游）"""
    declared = data.get('total')
    actual = len(data['projects'])
    ok = declared == actual
    return {
        'check': 'total 字段一致性',
        'status': 'PASS' if ok else 'FAIL',
        'detail': f'total 字段={declared}，实际项目数={actual}' if ok else f'total 字段({declared}) ≠ 实际项目数({actual})，须以 len(projects) 为准修正后重部署'
    }


def check_id_continuity(data):
    """检查 ID 连续性（2026-09-03 用户确认：ID 断档为删除过期项目的自然遗留，保持 id 稳定不重排，降级为 INFO）"""
    ids = [int(p['id']) for p in data['projects']]
    expected = list(range(1, len(data['projects']) + 1))
    is_continuous = ids == expected
    return {
        'check': 'ID 连续性',
        'status': 'PASS' if is_continuous else 'INFO',
        'detail': f'1-{len(data["projects"])} 连续' if is_continuous else f'存在断档（历史删除遗留，id 保持稳定不重排）: 当前最大 id={max(ids)}，共 {len(ids)} 个项目'
    }

def check_required_fields(data):
    """检查必填字段"""
    required = ['id', 'region', 'province', 'company', 'project', 'overview', 'deadline', 'method', 'contact', 'tags', 'rec', 'url']
    issues = []
    for p in data['projects']:
        for f in required:
            if f not in p or not p.get(f):
                issues.append(f"[id={p.get('id', '?')}] 缺少 {f}")
    return {
        'check': '必填字段完整性',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': f'全部完整' if not issues else f'{len(issues)} 个问题: {issues[:3]}'
    }

def check_source_field(data):
    """检查 source 字段"""
    issues = []
    for p in data['projects']:
        src = p.get('source', '')
        if not src or src == 'undefined':
            issues.append(f"[id={p['id']}] {p['company']} source 缺失或 undefined")
    return {
        'check': 'source 字段',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个问题: {issues[:3]}'
    }

def check_no_dash_overview(data):
    """检查 overview 不为 '-'"""
    issues = []
    for p in data['projects']:
        if p.get('overview') == '-':
            issues.append(f"[id={p['id']}] {p['company']}")
    return {
        'check': 'overview 不为 "-"',
        'status': 'PASS' if not issues else 'WARN',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个项目 overview="-"'
    }

def check_no_dash_contact(data):
    """检查 contact 不为 '-'"""
    issues = []
    for p in data['projects']:
        if p.get('contact') == '-':
            issues.append(f"[id={p['id']}] {p['company']}")
    return {
        'check': 'contact 不为 "-"',
        'status': 'PASS' if not issues else 'WARN',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个项目 contact="-"'
    }

def check_rec_values(data):
    """检查投标建议值有效性"""
    valid = set(REC_PRIORITY.keys())
    issues = []
    for p in data['projects']:
        if p.get('rec') not in valid:
            issues.append(f"[id={p['id']}] {p['company']}: '{p.get('rec')}'")
    return {
        'check': '投标建议有效性',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个无效: {issues[:3]}'
    }

def check_method_values(data):
    """检查招标方式有效性"""
    issues = []
    for p in data['projects']:
        if p.get('method') not in VALID_METHODS:
            issues.append(f"[id={p['id']}] {p['company']}: '{p.get('method')}'")
    return {
        'check': '招标方式有效性',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个无效: {issues[:3]}'
    }

def check_region_province_consistency(data):
    """检查 region/province 一致性"""
    region_province_map = {
        '东北': ['黑龙江', '吉林', '辽宁'],
        '华北': ['内蒙古', '北京', '天津', '河北', '山西'],
        '西北': ['陕西', '甘肃', '宁夏', '青海', '新疆'],
        '华东': ['山东', '江苏', '浙江', '安徽', '福建', '江西', '上海'],
        '华中': ['河南', '湖北', '湖南'],
        '西南': ['重庆', '四川', '贵州', '云南', '西藏'],
        '华南': ['广东', '广西', '海南'],
    }
    issues = []
    for p in data['projects']:
        r, prov = p.get('region', ''), p.get('province', '')
        if r in region_province_map and prov not in region_province_map[r]:
            issues.append(f"[id={p['id']}] {p['company']}: region='{r}' vs province='{prov}'")
    return {
        'check': '大区/省份一致性',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': f'全部一致' if not issues else f'{len(issues)} 个不一致: {issues[:3]}'
    }

def check_company_short_name(data):
    """2026-12-28 周老师抓包全称分行上板后固化：独立判据（不调用 normalize_company，防自证盲区），
    板上 company 禁止出现 股份有限公司/有限责任公司 或以 有限公司 结尾，且须与 normalize_company 幂等结果一致。"""
    from config import normalize_company
    bad = []
    for p in data['projects']:
        s = (p.get('company') or '').strip()
        if ('股份有限公司' in s or '有限责任公司' in s or s.endswith('有限公司')
                or '农村商业银行' in s or '农村商业联合银行' in s
                or not s or normalize_company(s) != s):
            bad.append((p.get('id'), s, normalize_company(s)))
    return {
        'check': '招标单位简称独立硬检',
        'status': 'PASS' if not bad else 'FAIL',
        'detail': '全部规范简称' if not bad else f'{len(bad)} 条非规范简称: {bad[:5]}'
    }

def check_bpo_free(data):
    """2026-12-10 BPO 混入事故固化：板上不得存在纯业务外包项目（config.is_bpo 单源）。
    系统建设/维保/软件类即使含客服、外呼等词也不拦截（判据内置除外规则）。"""
    from config import is_bpo
    bad = [(p['id'], p.get('company'), p.get('project', '')[:30]) for p in data['projects'] if is_bpo(p.get('project', ''))]
    return {
        'check': 'BPO业务外包排除',
        'status': 'PASS' if not bad else 'FAIL',
        'detail': '无BPO项目' if not bad else f'{len(bad)} 条 BPO: {bad[:3]}'
    }

def check_budget_unit(data):
    """2026-12-10 预算单位混排事故固化：板上预算一律「万元」单口径（'-'除外），
    出现「元」尾/裸数字/other 一律 FAIL。与 config.normalize_budget 万元单口径根治同源。"""
    bad = [(p['id'], p.get('company'), p.get('budget')) for p in data['projects']
           if str(p.get('budget', '-')) != '-' and not re.fullmatch(r'\d+(\.\d+)?万元', str(p.get('budget')))]
    return {
        'check': '预算单位统一(万元)',
        'status': 'PASS' if not bad else 'FAIL',
        'detail': '全部万元口径' if not bad else f'{len(bad)} 条非万元: {bad[:3]}'
    }

def check_geo_consistency(data):
    """2026-12-09 省份兜底错配事故固化：板上每条省份必须与 geo(company) 复算一致（FAIL 级）。
    geo() 单源在 tools/decide_exec.py（ORG_HQ 总部表+城市表+兜底），此处消费防回归。"""
    import sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
    from decide_exec import geo
    issues = []
    for p in data['projects']:
        r, prov = geo(p.get('company', ''))
        if prov != p.get('province'):
            issues.append(f"[id={p['id']}] {p['company']}: 板上='{p.get('province')}' vs geo='{prov}'")
    return {
        'check': '省份归属一致性(geo复算)',
        'status': 'PASS' if not issues else 'FAIL',
        'detail': '全部一致' if not issues else f'{len(issues)} 个不一致: {issues[:3]}'
    }

def check_tags_validity(data):
    """检查标签有效性"""
    issues = []
    for p in data['projects']:
        for t in p.get('tags', []):
            if t not in VALID_TAGS:
                issues.append(f"[id={p['id']}] {p['company']}: '{t}'")
    return {
        'check': '标签有效性',
        'status': 'PASS' if not issues else 'WARN',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个无效标签: {issues[:3]}'
    }

def check_title_tag(data, content):
    """检查 <title> 标签是否与版本号/日期一致"""
    title_match = re.search(r'<title>(.*?)</title>', content)
    if not title_match:
        return {'check': 'title 标签', 'status': 'FAIL', 'detail': '未找到 <title> 标签'}
    
    title = title_match.group(1)
    expected_date = data.get('date', '')
    expected_version = data.get('version', '')
    
    date_ok = expected_date in title
    version_ok = expected_version in title
    
    status = 'PASS' if (date_ok and version_ok) else 'FAIL'
    detail = f'title="{title[:50]}...", 日期匹配: {date_ok}, 版本匹配: {version_ok}'
    
    return {
        'check': 'title 标签一致性',
        'status': status,
        'detail': detail
    }

def check_deadline_format(data):
    """检查 deadline 格式（不应为纯 '-'）"""
    issues = []
    for p in data['projects']:
        dl = p.get('deadline', '')
        if dl == '-':
            issues.append(f"[id={p['id']}] {p['company']}")
    return {
        'check': 'deadline 格式',
        'status': 'PASS' if not issues else 'WARN',
        'detail': f'全部有效' if not issues else f'{len(issues)} 个 deadline="-"'
    }

def check_stale_projects(data):
    """检查已截止项目是否堆积（超过昨天+1天）"""
    today = date.today()
    cutoff = today - timedelta(days=2)
    issues = []
    for p in data['projects']:
        rec = p.get('rec', '')
        if '已截止' not in rec:
            continue
        dl = p.get('deadline', '')
        m = re.search(r'(\d{4}-\d{2}-\d{2})', str(dl))
        if m:
            dl_date = datetime.strptime(m.group(1), '%Y-%m-%d').date()
            if dl_date < cutoff:
                issues.append(f"[id={p['id']}] {p['company']} deadline={dl} (早于 {cutoff})")
    return {
        'check': '已截止项目堆积',
        'status': 'PASS' if not issues else 'WARN',
        'detail': f'无堆积' if not issues else f'{len(issues)} 个项目已过期但未删除'
    }

def check_skill_version_sync():
    """检查 SKILL.md 中 PROVINCE_ORDER 与 index.html 是否一致"""
    with open(SKILL_PATH, 'r', encoding='utf-8') as f:
        skill_content = f.read()
    with open(HTML_PATH, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    skill_match = re.search(r'PROVINCE_ORDER = \{(.*?)\n\}', skill_content, re.DOTALL)
    html_match = re.search(r'PROVINCE_ORDER = \{(.*?)\n\};', html_content, re.DOTALL)
    
    if not skill_match or not html_match:
        return {
            'check': 'SKILL.md 与 index.html 排序定义一致性',
            'status': 'WARN',
            'detail': '无法定位 PROVINCE_ORDER 定义'
        }
    
    skill_pairs = set(re.findall(r"'([^']+)':\s*(\d+)", skill_match.group(1)))
    html_pairs = set(re.findall(r"'([^']+)':\s*(\d+)", html_match.group(1)))
    
    match = skill_pairs == html_pairs
    return {
        'check': 'SKILL.md 与 index.html 排序定义一致性',
        'status': 'PASS' if match else 'FAIL',
        'detail': f'PROVINCE_ORDER 一致 ({len(skill_pairs)} 项)' if match else f'不一致: SKILL={len(skill_pairs)}项, HTML={len(html_pairs)}项'
    }

def check_cron_status():
    """检查 cron 定时任务状态"""
    return {
        'check': 'cron 定时任务状态',
        'status': 'INFO',
        'detail': '请手动运行: Cron(action="status") 查看 3 个任务是否启用且最近有执行记录'
    }

def check_embedded_bloat():
    """内嵌资源体积闸（2026-11-20 追加，周老师钦定同类防复发）：单文件看板任何 base64
    内嵌资源过大 → 首屏体积膨胀、HTML 未下完 JS 不执行（11-19 厂商看板签章 1.25MB 把
    外网页撑到 1.77MB、手机白屏 1 分钟实证）。判据：单块 base64 >100KB 或单文件总量
    >300KB → WARN（整改口径=资源静态化外链，禁整图 dataURI 内嵌）。"""
    import glob
    pat = re.compile(r'data:[\w/.+-]+;base64,([A-Za-z0-9+/=]+)')
    targets = [HTML_PATH, os.path.join(os.path.dirname(HTML_PATH) or '.', 'decide.html')]
    hits = []
    for f in targets:
        if not os.path.exists(f):
            continue
        with open(f, encoding='utf-8', errors='ignore') as fh:
            chunks = [len(m.group(1)) for m in pat.finditer(fh.read())]
        for ln in chunks:
            if ln > 100 * 1024:
                hits.append(f"{os.path.basename(f)}: 单块内嵌base64 {ln//1024}KB（>100KB闸）")
                break
        if sum(chunks) > 300 * 1024:
            hits.append(f"{os.path.basename(f)}: base64总量 {sum(chunks)//1024}KB（>300KB闸）")
    return {
        'check': '内嵌资源体积闸',
        'status': 'PASS' if not hits else 'WARN',
        'detail': '无 oversized 内嵌资源' if not hits else '；'.join(hits[:3])
    }


def run_all_checks():
    data, content = parse_html()
    if not data:
        print("❌ 无法解析 index.html，请检查文件")
        sys.exit(1)
    
    results = []
    results.append(check_sorting(data))
    results.append(check_total_field(data))
    results.append(check_duplicates(data))
    results.append(check_id_continuity(data))
    results.append(check_required_fields(data))
    results.append(check_source_field(data))
    results.append(check_no_dash_overview(data))
    results.append(check_no_dash_contact(data))
    results.append(check_rec_values(data))
    results.append(check_method_values(data))
    results.append(check_region_province_consistency(data))
    results.append(check_geo_consistency(data))
    results.append(check_budget_unit(data))
    results.append(check_bpo_free(data))
    results.append(check_company_short_name(data))
    results.append(check_tags_validity(data))
    results.append(check_deadline_format(data))
    results.append(check_stale_projects(data))
    results.append(check_title_tag(data, content))
    results.append(check_skill_version_sync())
    results.append(check_cron_status())
    results.append(check_embedded_bloat())
    
    print("=" * 60)
    print(f"恒生银信招标看板 - 全面健康自检报告")
    print(f"检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"版本: {data.get('version', '?')}, 项目数: {len(data['projects'])}")
    print("=" * 60)
    print()
    
    pass_count = fail_count = warn_count = 0
    for r in results:
        status = r['status']
        icon = {'PASS': '✅', 'FAIL': '❌', 'WARN': '⚠️', 'INFO': 'ℹ️'}.get(status, '?')
        print(f"{icon} {r['check']:30s} [{status:4s}] {r['detail']}")
        if status == 'PASS': pass_count += 1
        elif status == 'FAIL': fail_count += 1
        elif status == 'WARN': warn_count += 1
    
    print()
    print("-" * 60)
    print(f"总计: {pass_count} 通过, {fail_count} 失败, {warn_count} 警告, {len(results)-pass_count-fail_count-warn_count} 信息")
    
    if fail_count > 0:
        print(f"\n❌ 发现 {fail_count} 个失败项，需要立即修复！")
        sys.exit(1)
    elif warn_count > 0:
        print(f"\n⚠️ 发现 {warn_count} 个警告项，建议关注但无需立即修复。")
        sys.exit(0)
    else:
        print(f"\n✅ 所有检查通过，系统健康！")
        sys.exit(0)

if __name__ == '__main__':
    run_all_checks()
