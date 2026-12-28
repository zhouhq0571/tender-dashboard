#!/usr/bin/env python3
"""
招标看板 - 统一配置文件
用途：集中定义所有常量，确保各脚本一致性

使用方式：
    from config import REC_PRIORITY, REGION_ORDER, PROVINCE_ORDER, VALID_TAGS, VALID_METHODS

修改此文件后，所有引用脚本自动生效。
"""

# ========== 排序权重定义（与 index.html JS 完全一致）==========
REGION_ORDER = {
    '东北': 1, '华北': 2, '西北': 3, '华东': 4,
    '华中': 5, '西南': 6, '华南': 7,
}

PROVINCE_ORDER = {
    '黑龙江': 1, '吉林': 2, '辽宁': 3,
    '内蒙古': 4, '北京': 5, '天津': 6, '河北': 7, '山西': 8,
    '陕西': 9, '甘肃': 10, '宁夏': 11, '青海': 12, '新疆': 13,
    '山东': 14, '江苏': 15, '浙江': 16, '安徽': 17, '福建': 18, '江西': 19, '上海': 20,
    '河南': 21, '湖北': 22, '湖南': 23,
    '重庆': 24, '四川': 25, '贵州': 26, '云南': 27, '西藏': 28,
    '广东': 29, '广西': 30, '海南': 31,
}

REC_PRIORITY = {
    '🔥 ★★★ 强烈建议投标': 1,
    '⭐ ★★☆ 建议投标': 2,
    '👀 ★☆☆ 可关注': 3,
    '☆☆☆ 已截止': 4,
    '☆☆☆ 不建议': 5,
}

# 2026-12-28 周老师立规：看板在招库存下限 70 条，跌破（或未来 3 天按到期规则预计跌破）即触发主动找活
BOARD_MIN_STOCK = 70
BOARD_NORMAL_MIN = 80
BOARD_NORMAL_MAX = 120

# ========== 有效性定义 ==========
# 标准业务标签（15个，2026-09-07 用户确认：新增"公司金融"（票据/财资/支付/国结/资金监管/三方存管/银证转账类，
# 对应恒生启金业务范畴）；"金融市场/资金/同业"更名为"金市/资金/同业"。与每日任务 prompt 数据字典、
# SKILL.md 固定标准标签列表、看板筛选按钮四方一致。
# 标准标签中没有"资金业务"、"人力外包入围"、"核心系统"、"咨询服务"；
# "其他"为合法标签，仅用于确实不属于其他类别的项目）
VALID_TAGS = {
    '财富管理', '资产管理', '资产托管', '资产服务信托', '金市/资金/同业', '公司金融',
    '风控合规', '数据平台', '数据服务', '渠道系统', '信创',
    '运维服务', '人力外包', '大模型应用', '其他'
}

VALID_METHODS = {
    '公开招标', '邀请招标', '竞争性谈判', '竞争性磋商',
    '单一来源采购', '询价采购', '框架协议', '供应商征集', '比选采购', '其他'
}

# 2026-09-30 新增：信息来源归一化（同一信源只许一种写法）
# 用法：写入前一律过 normalize_source()；BLOCKED_SOURCE_PATTERNS 用于硬检拦截别名
# 2026-10-15 规范升级（用户批准）：信源分两类命名——
#   网站类裸名（千里马招标网/移动支付网/快查/乐采云平台…）；
#   公众号类统一带（公众号）后缀（银行科技研究社（公众号）/智探AI应用（公众号））；
#   检索方式括注（VIP详情/订阅等）一律剥除，语义并入 overview。
SOURCE_ALIASES = {
    '千里马订阅': '千里马招标网',
    '千里马招标网订阅': '千里马招标网',
    '千里马招标网（订阅）': '千里马招标网',
    '千里马招标网（VIP详情）': '千里马招标网',
    '银行科技研究社（微信公众号）': '银行科技研究社（公众号）',
    '微信公众号（银行科技研究社）': '银行科技研究社（公众号）',
    '银行科技研究社': '银行科技研究社（公众号）',
    '微信公众号（智探AI应用）': '智探AI应用（公众号）',
    '智探AI应用': '智探AI应用（公众号）',
}

# 来源中出现以下特征即判定为别名/非规范写法，硬检直接拦截
# （"XX订阅"本质是XX，渠道差异不入 source；公众号只写（公众号））
BLOCKED_SOURCE_PATTERNS = ('订阅', '（微信公众号）', '微信公众号（', '千里马招标网（')


def normalize_source(s):
    """信息来源归一化：先查别名表，再清尾部渠道括注（如 千里马招标网（天津银行招标公告））。
    硬检口径：normalize_source(source) != source 即非规范写法，拦截。"""
    s = (s or '').strip()
    if s in SOURCE_ALIASES:
        return SOURCE_ALIASES[s]
    for main in ('千里马招标网',):
        if s.startswith(main):
            return main
    return s

# ========== 2026-11-19 规则 O-招标单位简称：代码硬检（周老师抓包"简称规则失守"后固化）==========
# 失守根因：简称映射只写在 SKILL.md 文档表里，代码层无任何函数消费，执行全靠模型记忆→必漏。
# 本函数为唯一口径（与 normalize_source 同构），消费方：validate_new_projects.py（上板前校验）、
# safe_deploy.sh（部署兜底闸）、定时任务/自动化上板组记录。新增映射只改本表，映射表与 SKILL.md 同名节同步。
COMPANY_SHORT_MAP = {
    # 2026-11 前技能表既有 11 条
    '中国人民银行清算总中心': '清算总中心',
    '山东省农村信用社联合社': '山东农信',
    '中邮消费金融有限公司': '中邮消金',
    '广州农村商业银行': '广州农商行',
    '五矿国际信托有限公司': '五矿信托',
    '中国邮政储蓄银行': '邮储银行',
    # 2026-11-19 板上存量抓包新增（简称取板上/历史文本惯用写法）
    '北京农村商业银行股份有限公司': '北京农商银行',
    '北京农村商业银行': '北京农商银行',
    '陕西秦农农村商业银行股份有限公司': '秦农银行',
    '青岛农村商业银行股份有限公司': '青岛农商银行',
    '重庆农村商业银行股份有限公司': '重庆农商银行',
    '重庆农村商业银行': '重庆农商银行',
    '贵阳农村商业银行股份有限公司': '贵阳农商银行',
    '河北省农村信用社联合社': '河北农信',
    '中国银行股份有限公司宁波市分行': '中国银行宁波分行',
    '中国银行宁波市分行': '中国银行宁波分行',
    '上海农商银行集中采购中心': '上海农商银行',
}
COMPANY_SUFFIXES = ('股份有限公司', '有限责任公司', '有限公司')
COMPANY_CENTER_TAILS = ('集中采购中心', '采购中心')

# ========== 2026-11-20 规则 O-机构范围硬检：步骤2.5条件1代码化（00:09 事故固化）==========
# 失守根因：步骤2.5「招标单位仅限银行（含农信/农商行）/银行理财子/信托公司/银行系金科」
# 只写在 SKILL.md 文档里，代码层无任何函数消费；JSONL 批次又直接信上游 is_fin_inst
# （周报通道宽口径，持牌即真，含保险/证券/基金/期货）→ 保险/证券条目混入送审被用户抓包。
# 本函数为唯一代码口径（与 normalize_company 同构），消费方：validate_new_projects.py、
# safe_deploy.sh（部署兜底闸）、候选送审管线。新增口径只改本表。
# 判定顺序：先排除（硬拦截）→ 再纳入（放行）→ 皆未命中（警告，交人审，不拦截）。
BOARD_EXCLUDE_KEYWORDS = (
    '保险', '人寿', '财产保险', '财险', '人身险', '健康险', '养老险',   # 保险机构（含银行系保险，条件1不含）
    '证券', '期货', '基金管理', '基金销售', '私募',                      # 证券/基金/私募
    '资产管理', '资本管理',                                            # 保险资管/券商资管（银行系理财子走"理财"关键词不受影响）
    '金融资产投资',                                                   # AIC（建信AIC 等，板上无先例）
    '集团财务', '财务有限责任公司', '财务股份有限公司',                 # 企业集团财务公司（非银信口径）
    '金融租赁', '融资租赁', '汽车金融',                                # 其他非银机构
)
BOARD_INCLUDE_KEYWORDS = (
    '银行', '农商', '农信', '信用社', '储蓄银行',                        # 银行（含农信社/农商行/住房储蓄银行）
    '理财',                                                          # 银行理财子（宁银理财/建信理财…）
    '信托',                                                          # 信托公司
    '消金', '消费金融',                                               # 银行系消费金融（中邮消金 11月前既有口径）
    '金融科技', '金科', '清算总中心',                                  # 银行系金科 / 人行清算总中心
    # ==== 2026-12-12 口径变更（周老师 16:29 钦定）：银行业监管机构 + 银行业金融基础设施机构上板 ====
    '人民银行', '金融监管', '金融监督管理', '银保监', '监管局',                   # 银行业监管：人行/金融监管总局（监督管理）及派出监管局
    '征信中心', '清算中心', '农信银',                                  # 金融基础设施：人行征信中心/农信银/城商行资金清算中心等
    '银联', '网联', '中央国债登记结算', '上海清算所', '上清所',              # 银行卡/网络支付/登记结算/清算基础设施
    '理财登', '理财登记', '信托登', '中信登',                          # 理财/信托行业基础设施：理财登记托管中心、信托登记
    '信保基金', '保障基金', '存款保险',                                # 信托业保障基金、存款保险基金管理（银行业基础设施）
)

# 2026-12-12 口径变更补充：强纳入名单（在排除词之前判定）。
# 背景：存款保险基金管理有限责任公司含「保险」字面，会被 BOARD_EXCLUDE_KEYWORDS 误拦，
# 但属周老师钦定的银行业金融基础设施，故设优先纳入通道。只收全称特征词，避免误放行保险机构。
BOARD_STRONG_INCLUDE = (
    '存款保险基金',
)

def company_board_scope(name):
    """招标单位是否在看板机构范围内（SKILL.md 步骤2.5条件1）。
    返回 (verdict, reason)：verdict ∈ {'ok','warn','block'}。
    硬检口径：block 必须拦截；warn 不拦截但须人工确认。"""
    s = (name or '').strip()
    if not s:
        return ('block', '招标单位为空')
    for kw in BOARD_STRONG_INCLUDE:
        if kw in s:
            return ('ok', f'命中机构强纳入词「{kw}」（银行业金融基础设施，优先于排除词）')
    for kw in BOARD_EXCLUDE_KEYWORDS:
        if kw in s:
            return ('block', f'命中机构排除词「{kw}」（非步骤2.5条件1四类机构）')
    for kw in BOARD_INCLUDE_KEYWORDS:
        if kw in s:
            return ('ok', f'命中机构纳入词「{kw}」')
    return ('warn', '机构类型未命中纳入/排除词表，需人工确认是否为银行/理财子/信托/银行系金科/银行业监管机构/金融基础设施')

# 2026-12-10 BPO 混入事故固化（周老师抓包 2400 万客服外包）：纯业务运营外包排除口径。
# 判据=双条件：业务运营词（客服/呼叫/坐席/大堂/营销/扫描/档案/录入/催收等）
#            AND 用工形态词（外包/驻场/人力外包/劳务/派遣）。
# 单有运营词不排（「智能客服2.0系统」「外呼营销系统大模型升级」是 IT 建设，保留）；
# 单有形态词不排（「系统运维外包」含系统主体，保留——运维外包归人审）。例外：综合客服外包必排。
BPO_OPS_WORDS = ('客服', '呼叫中心', '坐席', '大堂', '电销', '外呼', '营销', '催收',
                 '凭证扫描', '扫描业务', '档案', '录入', '保洁', '保安', '秩序维护')
BPO_LABOR_WORDS = ('外包', '驻场', '人力外包', '劳务', '派遣', '人力服务', '人力资源服务')

def is_bpo(title):
    """纯业务 BPO 外包判别（config 单源，sweep 管线/jsonl_board_filter/health_check 三处消费）。"""
    s = (title or '')
    if '综合客服外包' in s:
        return True
    # 驻场运维/服务（无建设动词）= 人力外包形态，直接判 BPO
    if '驻场' in s and not any(k in s for k in ('建设', '开发', '升级', '改造')):
        return True
    ops = [w for w in BPO_OPS_WORDS if w in s]
    if not ops:
        return False
    # 系统/平台建设类除外：含「系统/平台/软件」建设动词时不视为 BPO
    if any(k in s for k in ('系统建设', '平台建', '系统升级', '平台升级', '系统开发', '软件开发', '大模型', '需求调研')):
        return False
    return any(w in s for w in BPO_LABOR_WORDS)

def normalize_company(c):
    """招标单位简称归一化：先查映射表，再剥法定的组织形式后缀与采购中心尾缀。
    硬检口径：normalize_company(company) != company 即非规范写法，拦截。"""
    s = (c or '').strip()
    if s in COMPANY_SHORT_MAP:
        return COMPANY_SHORT_MAP[s]
    t = s
    for tail in COMPANY_CENTER_TAILS:
        if t.endswith(tail):
            t = t[:-len(tail)]
    for suf in COMPANY_SUFFIXES:
        if t.endswith(suf) and len(t) > len(suf) + 2:
            t = t[:-len(suf)]
            break
    return t if t else s

VALID_REGIONS = {'东北', '华北', '西北', '华东', '华中', '西南', '华南'}
VALID_PROVINCES = set(PROVINCE_ORDER.keys())

# 投标建议的所有有效值（用于验证）
VALID_RECS = list(REC_PRIORITY.keys())

# ========== 路径配置 ==========
REPO_DIR = "/Users/zhouhq/Documents/kimi/workspace/bidding-daily"
HTML_PATH = f"{REPO_DIR}/index.html"
SKILL_PATH = "/Users/zhouhq/.kimi/daimon/skills/tender-daily-dispatch/SKILL.md"

# ========== 排序键函数（供各脚本使用）==========
def sort_key(p):
    """
    统一的排序键函数
    与 index.html 中的 JavaScript 排序逻辑完全一致
    
    排序规则：大区 → 省份 → 投标建议优先级 → 截止日期
    """
    return (
        REGION_ORDER.get(p.get('region', ''), 99),
        PROVINCE_ORDER.get(p.get('province', ''), 99),
        REC_PRIORITY.get(p.get('rec', ''), 99),
        p.get('deadline', '9999-99-99')
    )

def parse_deadline(d):
    """解析截止日期，返回可比较的字符串"""
    if not d or d == '-' or '另行通知' in str(d):
        return '9999-99-99'
    import re
    m = re.search(r'(\d{4}-\d{2}-\d{2})', str(d))
    if m:
        return m.group(1)
    return '9999-99-99'

# 2026-10-30 规则 O-联系方式：联系方式硬检起始 id（含）——id >= 该值的新上板项目
# 必须带真实"项目咨询/联系方式"内容（联系人/电话/邮箱/代理机构至少一项），禁止 '-'；
# 在板历史项（id < 该值）不在硬检范围（已批量补全过一遍）。
CONTACT_HARD_CHECK_MIN_ID = 173

# ========== 2026-11-02 规则 P-预算纯金额（全场景唯一口径）==========
# 2026-08-24 立规"预算金额字段只写金额"，但直至 11-02 未固化为硬检，
# validate/safe_deploy 只查存在性不查格式，致"未披露/1500万元（预估）/954万元（最高限价，含税）"
# 混入在板数据（用户 11-02 10:13 质检查获）。本模块为唯一口径，消费方：
#   validate_new_projects.py（上板前校验）、safe_deploy.sh（部署兜底闸）、晨报候选产出（pending 落盘前）。
import re as _re

BUDGET_OK_RE = _re.compile(r'-|\d+(\.\d+)?(万)?元')

# 预算中的修饰字样（需剥离挪去 overview/note，不得留在 budget 字段）
BUDGET_MODIFIER_WORDS = ('未披露', '未公布', '不详', '未知', '预估', '预计', '参考价', '最高限价', '限价',
                         '含税', '不含税', '暂估', '约')

def normalize_budget(b, note_sink=None):
    """按规则 P 归一预算字段，返回纯金额（如 '60万元'、'500元'）或 '-'。

    b: 原始预算字符串（任意脏格式）。
    note_sink: 可选 list；剥离出的修饰字样（如 '（预估）'、'最高限价，含税'）追加进去，
               供调用方写入 overview/note，保证信息不丢。
    未知/空/未披露类一律 '-'
    """
    s = str(b or '').strip()
    if s in ('', '-', '/', '无', '暂无') or any(w in s for w in ('未披露', '未公布', '不详', '未知')):
        return '-'
    m = _re.fullmatch(r'(\d+(?:\.\d+)?)(万)?元(.*)', s)
    if m:
        rest = m.group(3).strip().strip('（）() ').strip('，, ')
        if note_sink is not None and rest:
            note_sink.append(rest)
        # 2026-12-10 单位混排事故根治：板上预算一律「万元」单单位，元/裸数字一律折算
        v = float(m.group(1))
        if m.group(2):
            return m.group(1) + '万元'  # 万元形态原样保留精度（85.50万≠85.5万的既有判例）
        v = v / 10000
        return (f'{v:.2f}'.rstrip('0').rstrip('.') if v != int(v) else f'{v:.0f}') + '万元'
    # 2026-12-09 工银理财180万丢失事故根修：上游常见「纯数字预算」无单位——
    # 快查/千里马结构化金额以「元」为单位（如 1800000），JSONL budget_wan 以「万」为单位（如 15.91）。
    # 口径：裸数字 <1000 视为万元（budget_wan 域），>=1000 视为元并折算万元（结构化元域）。
    mb = _re.fullmatch(r'(\d+(?:\.\d+)?)', s)
    if mb:
        v = float(mb.group(1))
        if v >= 1000:
            wan = v / 10000
            return (f'{wan:.0f}' if wan == int(wan) else f'{wan:g}') + '万元'
        return f'{mb.group(1)}万元'
    # 2026-12-10 补：「85.50万」无元字尾的历史形态 → 直接补「元」字走万元单口径
    mw = _re.fullmatch(r'(\d+(?:\.\d+)?)万', s)
    if mw:
        return mw.group(1) + '万元'
    # 非金额格式（纯修饰字样等）：整体挪入 note_sink
    if note_sink is not None:
        note_sink.append(s.strip('（）() '))
        return '-'
    return s if BUDGET_OK_RE.fullmatch(s) else '-'
