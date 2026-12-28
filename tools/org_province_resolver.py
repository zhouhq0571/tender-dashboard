#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""招标机构省份自动核查器（2026-12-28 周老师立规：天眼查/快查查，注册地与办公地不一致优先办公地，再不清楚直接问周老师）。

优先级与防错铁律：
1. 周老师指定 overrides（ORG_PROVINCE_OVERRIDES / registry 内 manual_override）最高优先，永不覆盖。
2. decide_exec.geo 先查显式总部表（含昆仑银行=北京等已核总部，防被昆仑工商注册地新疆带偏），未命中再查本模块缓存。
3. 未收录陌生机构自动查天眼查（会员内置 agent-gw 额度，不扣私人现金；持久日调用硬上限 120 次保护阀，低于 150 红线）。
   - company_search 核身取 creditCode（排除跨机构/错分行候选）→ 工商基本信息 regLocation + 企业年报最新 postalAddress（通信/办公线索）。
   - 优先取办公/通信线索省（postalAddress 可解析且与 regLocation 不同则取前者，source=tyc_office_over_reg）；仅注册地可解析则取注册省并标 source=tyc_reg_only。
   - 天眼查失败/非大陆主体/超保护阀/无法提取省份 → 不猜省份，写入 reports/org_province_ask_user.json（ask_user 队列），由上板层暂缓并汇报请周老师指定。
CLI:
  python3 tools/org_province_resolver.py query "机构名1" "机构名2" ...   # 查询并写缓存（供上板钩子调用）
  python3 tools/org_province_resolver.py set "机构名" 省份              # 周老师指定省份后人工 override 落盘（最高优先）
"""
import sys, os, re, json, csv, time, subprocess
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
TOOLS = BASE / 'tools'
sys.path.insert(0, str(TOOLS))

REGISTRY = BASE / 'monitor' / 'org_province_registry.json'
USAGE = BASE / 'monitor' / 'tyc_daily_usage.json'
ASK_USER = BASE / 'reports' / 'org_province_ask_user.json'
TYC_TOOL = Path('/Users/zhouhq/Library/Application Support/kimi-desktop/daimon-share/daimon/runtime/kimi-code/home/plugins/managed/tianyancha/scripts/tianyancha_tool.py')
CACHE_DIR = BASE / 'monitor' / 'tyc_cache'

PROV_NAMES = ['黑龙江', '内蒙古', '广西', '宁夏', '新疆', '西藏', '北京', '天津', '上海', '重庆',
              '河北', '山西', '辽宁', '吉林', '江苏', '浙江', '安徽', '福建', '江西', '山东',
              '河南', '湖北', '湖南', '广东', '海南', '四川', '贵州', '云南', '陕西', '甘肃', '青海']

# 每日天眼查 API 调用硬上限（平台保护阀 150 次内留余量）
DAILY_API_CAP = 120
# 单次上板批次最多自动外查的新机构数（防异常大批次串行拖长执行器）
MAX_AUTO_PER_BATCH = 8


def _load_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except Exception:
        return default


def _save_json(p, obj):
    p = Path(p)
    tmp = str(p) + '.tmp'
    Path(tmp).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, p)


def prov_of_address(addr):
    """从地址文本提取省级短名（省名优先，其次常见地级市/城市反查）。"""
    s = (addr or '').strip()
    if not s:
        return None
    for p in PROV_NAMES:
        if s.startswith(p) or (p + '省') in s[:8] or (p + '市') in s[:6]:
            return p
    from decide_exec import EXTRA_CITY_PROV
    for city, prov in EXTRA_CITY_PROV.items():
        if city in s:
            return prov
    # 无省级前缀的"XX市/XX县"尝试
    return None


def _usage_inc(n):
    today = datetime.now().strftime('%Y-%m-%d')
    u = _load_json(USAGE, {})
    if u.get('date') != today:
        u = {'date': today, 'calls': 0}
    u['calls'] = int(u.get('calls', 0)) + n
    _save_json(USAGE, u)
    return u['calls']


def _usage_today():
    u = _load_json(USAGE, {})
    return int(u.get('calls', 0)) if u.get('date') == datetime.now().strftime('%Y-%m-%d') else 0


def _tyc_call(api_name, params, out_csv):
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    if out_csv.exists():
        out_csv.unlink()
    full = dict(params)
    if api_name != 'tianyancha_company_search':
        full['file_path'] = str(out_csv)
    else:
        full['file_path'] = str(out_csv)
    if _usage_today() >= DAILY_API_CAP:
        raise RuntimeError('TYC_DAILY_CAP_REACHED')
    r = subprocess.run(
        [sys.executable, str(TYC_TOOL), 'call', '--api-name', api_name, '--params-json', json.dumps(full, ensure_ascii=False)],
        cwd=str(CACHE_DIR), capture_output=True, text=True, timeout=60)
    _usage_inc(1)
    if r.returncode != 0 or not out_csv.exists():
        raise RuntimeError((r.stderr or r.stdout or 'tyc call failed')[:180])
    return list(csv.DictReader(out_csv.open(encoding='utf-8')))


def query_tianyancha(company):
    """真实查询天眼查：返回 {reg_prov, office_prov, chosen_prov, source, reg_name, credit_code, reg_location, office_addr}。"""
    tag = re.sub(r'\W+', '', company)[:16]
    rows = _tyc_call('tianyancha_company_search', {'search_keyword': company},
                     CACHE_DIR / f'qs_{tag}.csv')
    if not rows:
        raise RuntimeError('company_search 无结果')
    target_has_branch = any(w in company for w in ('分行', '支行', '营业部'))
    from config import normalize_company
    tnorm = re.sub(r'(有限责任公司|股份有限公司|有限公司)$', '', normalize_company(company))

    def rank(it):
        nm = re.sub(r'(有限责任公司|股份有限公司|有限公司)$', '', it.get('name') or '')
        st = it.get('regStatus') or ''
        score = 0
        if any(w in st for w in ('存续', '在业', '正常', '开业')):
            score += 10
        is_br = any(w in (it.get('name') or '') for w in ('分行', '支行', '营业部'))
        if not target_has_branch and is_br:
            score -= 100  # 目标是总行，严禁错配到某分行
        if nm == tnorm:
            score += 60
        elif nm.startswith(tnorm) or tnorm.startswith(nm):
            score += 25
        if it.get('creditCode'):
            score += 15
        return score

    cand = max(rows, key=rank)
    cc = cand.get('creditCode') or ''
    if not cc or not cc.startswith('9'):
        raise RuntimeError(f'非大陆统一社会信用代码主体: {cand.get("name")} ({cand.get("base")})')

    base_rows = _tyc_call('tianyancha_api_call', {
        'api_call_name': '工商信息-企业基本信息', 'api_call_params': {'keyword': cc}}, CACHE_DIR / f'bi_{tag}.csv')
    b = base_rows[0] if base_rows else {}
    reg_loc = b.get('regLocation') or cand.get('base') or ''
    reg_prov = prov_of_address(b.get('regLocation') or '') or prov_of_address(cand.get('base') or '')

    office_addr, office_prov = '', None
    try:
        ar = _tyc_call('tianyancha_api_call', {
            'api_call_name': '工商信息-企业年报', 'api_call_params': {'keyword': cc}}, CACHE_DIR / f'ar_{tag}.csv')
        def yr(it):
            try:
                return int(it.get('baseInfo.reportYear') or 0)
            except Exception:
                return 0
        ar.sort(key=yr, reverse=True)
        for a in ar:
            pa = a.get('baseInfo.postalAddress') or ''
            if pa:
                office_addr = pa
                office_prov = prov_of_address(pa)
                if office_prov:
                    break
    except Exception:
        office_prov = None  # 年报为空/超配额不影响基本信息已有结果，记录 office 缺失

    if office_prov:
        chosen = office_prov  # 规则：办公/通信地优先于注册地
        source = 'tyc_office_over_reg' if (reg_prov and reg_prov != office_prov) else 'tyc_office'
    elif reg_prov:
        chosen = reg_prov
        source = 'tyc_reg_only'
    else:
        chosen = None
        source = 'tyc_unresolved'

    return {
        'query': company, 'reg_name': b.get('name') or cand.get('name'), 'credit_code': cc,
        'reg_location': reg_loc, 'office_addr': office_addr,
        'reg_prov': reg_prov, 'office_prov': office_prov, 'chosen_prov': chosen, 'source': source,
        'queried_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }


def add_to_ask_user(company, project='', reason=''):
    q = _load_json(ASK_USER, [])
    if not any(x.get('company') == company for x in q):
        q.append({'company': company, 'project': project[:60], 'reason': reason,
                  'first_seen': datetime.now().strftime('%Y-%m-%d %H:%M')})
        _save_json(ASK_USER, q)


def set_manual(company, prov):
    if prov not in PROV_NAMES:
        raise ValueError(f'非法省份: {prov}')
    reg = _load_json(REGISTRY, {})
    key = re.sub(r'\s+', '', company)
    reg[key] = {'province': prov, 'source': 'manual_override', 'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M')}
    _save_json(REGISTRY, reg)
    # 同时移除待问队列中的该项（已解决）
    q = [x for x in _load_json(ASK_USER, []) if x.get('company') != company and re.sub(r'\s+', '', x.get('company', '')) != key]
    _save_json(ASK_USER, q)
    return reg[key]


def manual_override(company):
    reg = _load_json(REGISTRY, {})
    e = reg.get(re.sub(r'\s+', '', company or ''))
    return e.get('province') if e and e.get('source') == 'manual_override' else None


def cached_prov(company):
    """供 geo() 纯查表调用（绝不触网）：命中缓存返回省份短名，未命中 None。"""
    reg = _load_json(REGISTRY, {})
    key = re.sub(r'\s+', '', company or '')
    if key in reg:
        return reg[key].get('province')
    return None


def resolve(company, project='', allow_query=True):
    """供上板流程调用：先缓存→自动天眼查→写缓存；查不到入 ask_user 队列返回 None。"""
    cp = cached_prov(company)
    if cp:
        return cp
    if not allow_query:
        add_to_ask_user(company, project, '省份未收录且本轮自动查询额度已用完')
        return None
    try:
        info = query_tianyancha(company)
    except Exception as e:
        add_to_ask_user(company, project, f'天眼查自动核查未完成：{str(e)[:80]}')
        return None
    if info.get('chosen_prov'):
        reg = _load_json(REGISTRY, {})
        for k in {re.sub(r'\s+', '', company), info.get('reg_name') or ''}:
            if k:
                reg[k] = {'province': info['chosen_prov'], 'source': info['source'], 'evidence': info,
                          'updated_at': info['queried_at']}
        _save_json(REGISTRY, reg)
        return info['chosen_prov']
    add_to_ask_user(company, project, '天眼查工商/年报地址均未能解析出有效省份，需周老师指定办公地省份')
    return None


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'set':
        print(json.dumps(set_manual(sys.argv[2], sys.argv[3]), ensure_ascii=False))
    elif cmd == 'query':
        for c in sys.argv[2:]:
            print(c, '->', resolve(c))
