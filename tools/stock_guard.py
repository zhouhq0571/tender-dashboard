#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看板库存守卫 + 主动找活执行器（2026-12-28 周老师立规：低于 70 条提前主动找活）。

口径（config.BOARD_MIN_STOCK 单源）：
- low_stock：当前板上在招项目数 < 70。
- forecast_low：当前 >=70，但按"截止满 2 天删除"规则推演未来 3 天后 <70。
- ok：其余。

用法：
  python3 tools/stock_guard.py check              # 零 token 库存检查；写 reports/stock_alert.json，供 sync_loop_meta 挂载
  python3 tools/stock_guard.py collect [--deploy] # 主动找活：非轮换词补搜→dedup→硬闸→VIP详情补全→写待确认候选
"""
import sys, os, re, json, glob, time, shutil, subprocess
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TOOLS = BASE / 'tools'
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(TOOLS))

from config import normalize_company, BOARD_MIN_STOCK, BOARD_NORMAL_MIN, BOARD_NORMAL_MAX, company_board_scope, is_bpo  # noqa: E402

PENDING = BASE / 'pending_candidates.json'
ALERT_JSON = BASE / 'reports' / 'stock_alert.json'

# 补充主动词池（避开每日 rotation 的同日固定组合，重点覆盖恒生优势/在招高频品类；dedup_filter 负责跨日去重）
EXTRA_WORD_POOL = [
    '财富管理', '资产托管', '估值核算', '投顾', '票据', '司库',
    '理财销售', '养老金融', '跨境金融', '数字人民币', '数据治理', '数据服务',
    '智能投顾', '资管系统', '信创改造', '知识库', '智能运营', '风险预警',
    '监管数据', '统一报送', '客户信息', '远程银行', '开放银行', '中间业务',
]

STAGE_OR_PUB_DROP = re.compile(
    r'中标|成交结果|结果公示|结果公告|成交公示|采购结果|中选公告|事前公示|采购立项|候选人|终止公告|流标|废标|合同公告|采购意向|'
    r'单一来源|直接采购|续签|采购失败')
BIZ_REDLINE = re.compile(
    r'支付|清算|银联|跨行|信贷|手机银行|网银|银行卡|资产负债管理|核心系统|核心改造|核心换代|'
    r'存储采购|服务器采购|纯硬件|交换机|防火墙采购')


def _dl_date(s):
    m = re.search(r'(20\d{2})[\-\./年](\d{1,2})[\-\./月](\d{1,2})', s or '')
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
    except ValueError:
        return None


def compute_stock(projects, pend, today=None, threshold=BOARD_MIN_STOCK):
    """纯函数：计算当前库存、3 日内到期数、按删除规则 3 天后预计库存与状态。"""
    today = today or datetime.now().date()
    if isinstance(today, str):
        today = datetime.strptime(today, '%Y-%m-%d').date()
    total = len(projects)
    soon_dl = 0
    projected = 0
    for p in projects:
        dl = _dl_date(p.get('deadline'))
        if dl is None:
            projected += 1  # 无明确截止的项目不在短期到期清理内
            continue
        if today <= dl <= today + timedelta(days=3):
            soon_dl += 1
        # 第 k 天（k=0,1,2,3）执行时删除条件：today+k - dl >= 2 天 → k=3 时 dl <= today+1 被删
        if dl <= today + timedelta(days=1):
            pass
        else:
            projected += 1
    pending = sum(1 for e in pend if str(e.get('status', '待确认')) in ('待确认', 'None', ''))
    normal_min = BOARD_NORMAL_MIN
    if total < threshold:
        status, severity = 'low_stock', 'critical'
        msg = f'异常告警：库存 {total} 条跌破红线 {threshold}（正常区间 {normal_min}-{BOARD_NORMAL_MAX}），须查主采集/清理根因并强力找活'
    elif projected < threshold:
        status, severity = 'forecast_low', 'critical'
        msg = f'异常预警：当前 {total} 条但按到期规则 3 天后预计降至 {projected} 条（<{threshold}），提前找活'
    elif total < normal_min:
        status, severity = 'below_normal', 'warn'
        msg = f'库存偏薄：当前 {total} 条低于正常区间下限 {normal_min}（红线 {threshold}），继续主动找活补至 {normal_min}+'
    else:
        status, severity = 'ok', 'ok'
        msg = f'库存正常：当前 {total} 条（常规区间 {normal_min}-{BOARD_NORMAL_MAX}），3 天后预计 {projected} 条（红线 {threshold}）'
    return {
        'checked_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'threshold': threshold,
        'normal_range': [normal_min, BOARD_NORMAL_MAX],
        'severity': severity,
        'total': total,
        'expiring_3d': soon_dl,
        'projected_3d': projected,
        'pending_candidates': pending,
        'status': status,
        'need_find_work': status != 'ok',
        'message': msg,
    }


def attach_to_meta(meta, projects, pend, today=None):
    st = compute_stock(projects, pend, today=today)
    meta['stock'] = st
    ALERT_JSON.parent.mkdir(exist_ok=True)
    ALERT_JSON.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    return st


def _cmd_check():
    h = (BASE / 'index.html').read_text(encoding='utf-8')
    m = re.search(r'<script type="application/json" id="tender-data">(.*?)</script>', h, re.S)
    projects = json.loads(m.group(1)).get('projects', [])
    pend = json.loads(PENDING.read_text(encoding='utf-8'))
    st = compute_stock(projects, pend)
    ALERT_JSON.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(st, ensure_ascii=False))
    return 0


def clean_title(t):
    """剥掉千里马列表锚文本里的搜索提示尾巴，如 '( 财富管理 在正文中 )'，防止提示词反向污染预筛。"""
    t = re.sub(r'\s*[(（][^)）]*?在正文[^)）]*?[)）]\s*$', '', t or '')
    t = re.sub(r'\s*[(（]\s*[\u4e00-\u9fffA-Za-z0-9]+\s*在[^)）]{1,12}[)）]\s*$', '', t)
    return t.strip()


def clean_company(c):
    c = re.sub(r'企业信息.*$', '', c or '')
    c = re.sub(r'\s+', '', c).strip(' ：:，,。;；')
    if c.endswith('...') or c.endswith('…'):
        c = ''
    return c


NON_IT_TITLE = re.compile(
    r'立牌|标识|标牌|展板|印刷|宣传品|礼品|办公用品|家具|物业|保洁|安保|食堂|绿化|'
    r'装修|装饰|培训服务|培训项目|培训供应商|法律服务|律师|审计服务|资产评估|造价咨询|'
    r'招聘|会务|差旅|车辆|租车|粮油|饮用水|报警|安防监控工程')
IT_CORE = re.compile(r'系统|平台|软件|智能|大模型|人工智能|\bAI\b|数据|信创|信息技术|IT|数字化|运维|开发|测试')


def title_hard_ok(raw_title):
    t = clean_title(raw_title)
    if STAGE_OR_PUB_DROP.search(t) or BIZ_REDLINE.search(t) or is_bpo(t):
        return False
    if '反洗钱' in t and not re.search(r'信托|理财', t):
        return False  # 反洗钱红线仅限商业银行主体，信托/理财子全量放行
    if not IT_CORE.search(t):
        return False
    if NON_IT_TITLE.search(t) and not re.search(r'系统|平台|软件|信息化', t):
        return False
    # 清洗后的标题本体必须含银行/信托/理财/农信机构词，防止提示尾巴里的机构词造假
    if not re.search(r'银行|农商|农信|信托|理财', t):
        return False
    return True

def _parse_dl(info):
    raw = info.get('投标截止时间') or info.get('正文截止') or ''
    dl = _dl_date(raw)
    if not dl:
        return ''
    # 提取时分（若有）
    tm = re.search(r'(\d{1,2})[:：](\d{2})', raw)
    ds = dl.isoformat()
    return f'{ds} {int(tm.group(1)):02d}:{tm.group(2)}' if tm else ds


def _method_of(title):
    for k, v in [('竞争性磋商', '竞争性磋商'), ('磋商', '竞争性磋商'), ('竞争性谈判', '竞争性谈判'),
                 ('比选', '比选采购'), ('询比', '比选采购'), ('询价', '询价采购'),
                 ('公开招标', '公开招标'), ('邀请招标', '邀请招标'),
                 ('征集', '供应商征集'), ('框架协议', '框架协议')]:
        if k in title:
            return v
    return '其他'


def _tags_rec(title):
    pairs = [('大模型', '大模型应用'), ('智能体', '大模型应用'), ('AI', '大模型应用'),
             ('信创', '信创'), ('应用创新', '信创'), ('托管', '资产托管'), ('财富', '财富管理'), ('资管', '资产管理'), ('估值', '资产管理'),
             ('数据', '数据服务'), ('风险', '风控合规'), ('司库', '公司金融'),
             ('票据', '公司金融'), ('财资', '公司金融'), ('运维', '运维服务'),
             ('渠道', '渠道系统')]
    out = []
    for kw, t in pairs:
        if kw in title and t not in out:
            out.append(t)
    tags = '、'.join(out[:2]) if out else '其他'
    rec = '建议投标' if any(t in ('大模型应用', '财富管理', '资产管理', '资产托管') for t in out[:1]) else '可关注'
    return tags, rec



def _collect_kc_window(win_days, today, today_s, deploy):
    """快查宽窗口主动找活：kc_bid_fetch(win_days) → dedup_filter → 严闸 → 待确认（0 VIP 详情消耗）。"""
    t0 = time.time()
    r = subprocess.run([sys.executable, str(TOOLS / 'kc_bid_fetch.py'), str(win_days)],
                       capture_output=True, text=True, timeout=180, cwd=str(BASE))
    files = sorted(glob.glob(str(BASE / 'monitor' / 'new_items_kc_*.json')), key=os.path.getmtime)
    raw = []
    if files and os.path.getmtime(files[-1]) >= t0 - 5:
        raw = json.load(open(files[-1], encoding='utf-8')).get('new_items', [])
    deduped = []
    if raw:
        dr = subprocess.run([sys.executable, str(TOOLS / 'dedup_filter.py')],
                            input=json.dumps(raw, ensure_ascii=False), capture_output=True, text=True, timeout=120, cwd=str(BASE))
        if dr.returncode == 0 and dr.stdout.strip():
            deduped = json.loads(dr.stdout)

    from tools.dedup_filter import norm_title, load_board_titles, is_board_dup
    bt = load_board_titles()
    pend = json.loads(PENDING.read_text(encoding='utf-8'))
    seen_t = {norm_title(e.get('project', '')) for e in pend}
    max_no = max([e['push_no'] for e in pend if isinstance(e.get('push_no'), int)] or [0])
    added, checked = [], 0
    extra_tag = {'数字人民币': '渠道系统', '会话存档': '数据服务', '投资交易': '资产管理',
                 '应用创新': '信创', '组合管理': '资产管理', '反洗钱': '风控合规'}
    for x in deduped:
        checked += 1
        raw_t = x.get('title', '')
        m_b = re.search(r'^(.*?)（([^（）]+(?:公司|银行))）$', raw_t)
        proj = (m_b.group(1) if m_b else raw_t).strip()
        if proj.startswith('江西省机电设备') and '关于' in proj:
            proj = proj.split('关于', 1)[1]
        proj = clean_title(proj)
        nt = norm_title(proj)
        if not nt or nt in seen_t or is_board_dup(proj, bt):
            continue
        if not title_hard_ok(proj):
            continue
        if any(w in proj for w in ('法律顾问', '存储设备', '支付结算', '智慧医院', '调研咨询', '行政岗位', '办公设备外包')):
            continue
        d = _dl_date(x.get('deadline', ''))
        if not d or d < today + timedelta(days=2):
            continue
        contact = (x.get('contact') or '').strip()
        if not contact:
            continue
        cm = re.search(r'（([^（）]*(?:公司|银行))）\s*$', raw_t)
        comp = clean_company(cm.group(1)) if cm else ''
        if not comp or len(comp) < 4:
            base = re.sub(r'^.*?关于', '', raw_t)
            m2 = re.match(r'([\u4e00-\u9fff]{2,20}?(?:银行股份有限公司|农村商业银行|农商银行|银行|理财有限责任公司|信托股份有限公司|信托))', base)
            comp = m2.group(1) if m2 else ''
        scope_v, scope_why = company_board_scope(comp)
        if scope_v == 'block' or not comp or '招标' in comp:
            continue
        if ('信托' in comp or '理财' in comp) is False and '反洗钱' in proj:
            continue
        seen_t.add(nt)
        max_no += 1
        tags, rec = _tags_rec(proj)
        for kw, tg in extra_tag.items():
            if kw in proj or (kw == '应用创新' and '信息技术应用创新' in proj):
                tags = tg
                break
        notes = [f'快查{win_days}天宽窗主动找活']
        if scope_v == 'warn':
            notes.append('机构范围待裁决：' + scope_why)
        if '反洗钱' in proj:
            notes.append('信托/理财主体豁免商业银行反洗钱排除')
        if d <= today + timedelta(days=3):
            notes.append('窗口仅剩2-3天请速裁决')
        e = {'push_no': max_no, 'company': normalize_company(comp)[:40], 'project': proj[:90], 'budget': '-',
             'deadline': x['deadline'][:10], 'tags': tags, 'rec': rec, 'suggestion': rec,
             'method': _method_of(proj), 'contact': contact[:120], 'url': x['url'],
             'source': '快查', 'status': '待确认', 'batch': today_s, 'date': today_s,
             'source_channel': 'stock_guard', 'note': '；'.join(notes), 'board_id': None}
        pend.append(e)
        added.append(e)
    if added:
        json.dump(pend, open(PENDING, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    out = {'date': today_s, 'mode': f'kc_window_{win_days}d', 'kc_raw': len(raw), 'dedup_fresh': len(deduped),
           'checked': checked, 'added_pending': len(added),
           'candidates': [{'push_no': a['push_no'], 'company': a['company'], 'project': a['project'], 'deadline': a['deadline']} for a in added]}
    (BASE / 'reports' / f'stock_guard_collect_{today_s}_kc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(out, ensure_ascii=False), flush=True)
    if deploy:
        env = dict(os.environ, GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=5')
        with open(BASE / 'reports' / f'stock_guard_kc_deploy_{today_s}.log', 'w', encoding='utf-8') as lf:
            for cmd in ([sys.executable, 'build_decide_page.py'], [sys.executable, 'bump_version.py'], ['bash', 'safe_deploy.sh']):
                if subprocess.run(cmd, cwd=str(BASE), env=env, stdout=lf, stderr=subprocess.STDOUT).returncode != 0:
                    print(json.dumps({'deploy_failed': cmd}, ensure_ascii=False), flush=True)
                    return 1
        print(json.dumps({'deploy': 'ok'}, ensure_ascii=False), flush=True)
    return 0

def _cmd_collect(deploy=False, max_details=18, n_words=12):
    today = datetime.now().date()
    today_s = today.isoformat()
    t0 = time.time()
    if '--only-kc' in sys.argv:
        kc_w = int(sys.argv[sys.argv.index('--kc-window') + 1]) if '--kc-window' in sys.argv else 14
        return _collect_kc_window(kc_w, today, today_s, deploy)

    # 按日轮换偏移取补充词，避免每天只搜同一组
    off = (today.toordinal() * 7) % len(EXTRA_WORD_POOL)
    if '--kw-offset' in sys.argv:
        off = int(sys.argv[sys.argv.index('--kw-offset') + 1]) % len(EXTRA_WORD_POOL)
    kws = [EXTRA_WORD_POOL[(off + i) % len(EXTRA_WORD_POOL)] for i in range(n_words)]

    reuse_path = None
    if '--reuse' in sys.argv:
        reuse_path = sys.argv[sys.argv.index('--reuse') + 1]
    if reuse_path:
        items = json.load(open(reuse_path, encoding='utf-8')).get('new_items', [])
        ql_tail = f'reused {os.path.basename(reuse_path)}'
        from tools.dedup_filter import load_board_titles, is_board_dup
        bt = load_board_titles()
        seen_titles = {re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', (e.get('project') or '').lower()) for e in json.load(open(PENDING, encoding='utf-8'))}
        deduped = []
        for it in items:
            ct = clean_title(it.get('title', ''))
            nt = re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', ct.lower())
            if nt and nt not in seen_titles and not is_board_dup(ct, bt):
                deduped.append(it)
    else:
        r = subprocess.run([sys.executable, str(TOOLS / 'ql_vip_search.py'), *kws],
                           capture_output=True, text=True, timeout=900, cwd=str(BASE))
        ql_tail = (r.stdout or '')[-300:]
        files = sorted(glob.glob(str(BASE / 'monitor' / 'new_items_qlsearch_*.json')),
                       key=os.path.getmtime)
        items = []
        if files and os.path.getmtime(files[-1]) >= t0 - 5:
            items = json.load(open(files[-1], encoding='utf-8')).get('new_items', [])
        deduped = []
        if items:
            dr = subprocess.run([sys.executable, str(TOOLS / 'dedup_filter.py')],
                                input=json.dumps(items, ensure_ascii=False),
                                capture_output=True, text=True, timeout=120, cwd=str(BASE))
            if dr.returncode == 0 and dr.stdout.strip():
                deduped = json.loads(dr.stdout)

    # 硬闸预筛（标题层）：机构 block 剔、BPO 剔、结果/单一来源剔、业务范围红线剔
    pool, seen_t = [], set()
    from tools.dedup_filter import norm_title
    for it in deduped:
        it['title'] = clean_title(it.get('title', ''))
        t = it['title']
        nt = norm_title(t)
        if not nt or nt in seen_t:
            continue
        seen_t.add(nt)
        if not title_hard_ok(t):
            continue
        scope_v, scope_why = company_board_scope(t)
        if scope_v == 'block':
            continue
        it['_scope_warn'] = scope_why if scope_v == 'warn' else ''
        pool.append(it)

    pool = pool[:max_details]
    added = []
    detail_checked = 0
    if pool:
        from playwright.sync_api import sync_playwright
        from ql_vip_fetch import new_logged_in_context, fetch_bid
        pend = json.loads(PENDING.read_text(encoding='utf-8'))
        max_no = max([e['push_no'] for e in pend if isinstance(e.get('push_no'), int)] or [0])
        backup = BASE / 'monitor' / f'pending_backup_stockguard_{datetime.now():%Y%m%d_%H%M%S}.json'
        shutil.copy2(PENDING, backup)

        with sync_playwright() as p:
            ctx, _ = new_logged_in_context(p)
            page = ctx.new_page()
            for it in pool:
                m = re.search(r'bid-(\d+)\.html', it.get('url', ''))
                if not m:
                    continue
                try:
                    info = fetch_bid(page, m.group(1))
                except Exception as e:
                    info = {'error': str(e)[:120]}
                detail_checked += 1
                time.sleep(3)
                if info.get('masked'):
                    continue
                dl = _parse_dl(info)
                dl_d = _dl_date(dl)
                # 红线：截止须晚于今天
                if not dl_d or dl_d < today + timedelta(days=2):
                    continue
                company = clean_company(info.get('招标单位', ''))
                if not company or len(company) < 4:
                    cm = re.match(r'([^\s（(]{2,30}?(?:银行股份有限公司|银行有限责任公司|农村商业银行|银行|信托有限责任公司|信托股份有限公司|理财有限责任公司))', it['title'])
                    company = cm.group(1) if cm else (re.match(r'[^\s（(]{2,20}银行[^\s（(]{2,12}分行', it['title']).group(0) if re.match(r'[^\s（(]{2,20}银行[^\s（(]{2,12}分行', it['title']) else it['title'][:20])
                scope_v, scope_why = company_board_scope(company + ' ' + it['title'])
                if scope_v == 'block':
                    continue
                scope_extra = it.get('_scope_warn') or (scope_why if scope_v == 'warn' else '')
                budget = (info.get('招标估价') or '-').strip()
                contact = info.get('联系方式') or '待补（公告正文未提取到电话/邮箱）'
                tags, rec = _tags_rec(it['title'])
                max_no += 1
                entry = {
                    'push_no': max_no,
                    'company': normalize_company(company)[:40],
                    'project': re.sub(r'\s+收藏.*$', '', it['title']).strip()[:90],
                    'budget': budget,
                    'deadline': dl,
                    'tags': tags,
                    'rec': rec,
                    'suggestion': rec,
                    'method': _method_of(it['title']),
                    'contact': contact,
                    'url': info.get('原始来源') or it['url'],
                    'source': '千里马招标网',
                    'status': '待确认',
                    'batch': today_s,
                    'date': today_s,
                    'source_channel': 'stock_guard',
                    'note': '库存<70主动找活补搜' + ('；机构范围待裁决：' + scope_extra if scope_extra else ''),
                    'board_id': None,
                }
                pend.append(entry)
                added.append(entry)
            ctx.browser.close()
        if added:
            tmp = str(PENDING) + '.tmp'
            json.dump(pend, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
            os.replace(tmp, PENDING)

    out = {
        'date': today_s, 'keywords': kws, 'ql_tail': ql_tail,
        'ql_kept': len(items), 'dedup_fresh': len(deduped), 'prefilter_pool': len(pool),
        'detail_checked': detail_checked, 'added_pending': len(added),
        'candidates': [{'push_no': a['push_no'], 'company': a['company'], 'project': a['project'], 'deadline': a['deadline']} for a in added],
    }
    (BASE / 'reports').mkdir(exist_ok=True)
    (BASE / 'reports' / f'stock_guard_collect_{today_s}.json').write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(out, ensure_ascii=False))

    if deploy:
        # 部署唯一链路：日志写文件、直接校验 returncode，严禁管道吞退出码
        with open(BASE / 'reports' / f'stock_guard_deploy_{today_s}.log', 'w', encoding='utf-8') as lf:
            for cmd in ([sys.executable, 'build_decide_page.py'],
                        [sys.executable, 'bump_version.py'],
                        ['bash', 'safe_deploy.sh']):
                rc = subprocess.run(cmd, cwd=str(BASE), stdout=lf, stderr=subprocess.STDOUT).returncode
                if rc != 0:
                    print(json.dumps({'deploy_failed': cmd[0], 'rc': rc}, ensure_ascii=False))
                    return 1
        print(json.dumps({'deploy': 'ok'}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if cmd == 'collect':
        sys.exit(_cmd_collect(deploy='--deploy' in sys.argv))
    sys.exit(_cmd_check())
