#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""decide_exec.py — 候选决策一键执行器（2026-12-03 根治版：零模型搬砖，模型只传话）。

把"防串台→补链→上板→组件/决策页重建→bump→安全部署→台账回写→汇报"全链路压进一个脚本，
决策执行器 Automation 只需跑一条命令并回传 artifact，10 条目标 ≤3 分钟、token 降为原 1/5。

用法：
  python3 tools/decide_exec.py --batch 2026-12-03 --decisions '[{"push_no":1,"decision":"纳入","tags":"公司金融","rec":"建议投标"},...]'
      [--dry] [--no-fetch] [--root /path/to/bidding-daily]
  --dry      不部署（本地全链路验证用）
  --no-fetch 跳过联系方式补链（离线/自测用）
  --selftest 离线自测（/tmp 构造假工作区，全链路断言）

输出：末行 __ARTIFACT__{json}（执行器原样回传）；断点幂等（已决条目跳过）。"""
import argparse, json, os, re, subprocess, sys, time, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import sort_key, VALID_TAGS, VALID_RECS, normalize_budget, normalize_company, normalize_source

STAGE = {}
def tick(name):
    now = time.time()
    if '_last' in STAGE:
        STAGE[STAGE['_last']] = int((now - STAGE.pop('_t')) * 1000)
    STAGE['_last'] = name; STAGE['_t'] = now
def stage_done():
    if '_last' in STAGE:
        STAGE[STAGE['_last']] = int((time.time() - STAGE.pop('_t')) * 1000)
        STAGE.pop('_last')

REC_MAP = {'强烈建议投标': '🔥 ★★★ 强烈建议投标', '建议投标': '⭐ ★★☆ 建议投标', '可关注': '👀 ★☆☆ 可关注'}
REGION_OF = {'东北': ['黑龙江', '吉林', '辽宁'], '华北': ['内蒙古', '北京', '天津', '河北', '山西'],
             '西北': ['陕西', '甘肃', '宁夏', '青海', '新疆'], '华东': ['山东', '江苏', '浙江', '安徽', '福建', '江西', '上海'],
             '华中': ['河南', '湖北', '湖南'], '西南': ['重庆', '四川', '贵州', '云南', '西藏'],
             '华南': ['广东', '广西', '海南']}
PROVINCE_REGION = {p: r for r, ps in REGION_OF.items() for p in ps}

# 2026-12-09 省份错配事故根治（工银理财被兜成上海，全板22/69错配实证）：
# 全国型机构短名→总部省份。geo 判定顺序：机构名中带省/市地名（含分行）优先 → ORG_HQ → 兜底。
ORG_HQ = {'工银理财': '北京', '中银理财': '北京', '农银理财': '北京', '中邮理财': '北京', '建信理财': '广东',
          '交银理财': '上海', '招银理财': '广东', '平安理财': '广东', '广银理财': '上海', '民生理财': '北京',
          '信银理财': '上海', '浦银理财': '上海', '上银理财': '上海', '兴银理财': '福建', '浙银理财': '浙江',
          '杭银理财': '浙江', '宁银理财': '浙江', '苏银理财': '江苏', '南银理财': '江苏', '徽银理财': '安徽',
          '光大理财': '山东', '青银理财': '山东', '中信信托': '北京', '五矿国际信托': '北京', '国投泰康信托': '北京',
          '外贸信托': '北京', '建信信托': '北京', '华宝信托': '上海', '兴业信托': '福建', '中海信托': '上海',
          '陆家嘴信托': '上海', '长安国际信托': '陕西', '国元信托': '安徽', '杭州工商信托': '浙江',
          '光大兴陇信托': '北京', '中国金谷国际信托': '北京', '中国对外经济贸易信托': '北京',
          '五矿信托': '北京', '北银理财': '北京',
          '中国人民银行': '北京', '中国银行': '北京', '中国光大银行': '北京', '光大银行': '北京', '工行': '北京', '农行': '北京', '中行': '北京',
          '建行': '北京', '邮储银行': '北京', '人行': '北京', '国开行': '北京', '农发行': '北京', '兴业银行': '福建',
          '齐鲁银行': '山东',
          '中国农业发展银行': '北京', '国家开发银行': '北京', '交行': '上海', '进出口银行': '北京', '邢台银行': '河北',
          '嘉兴银行': '浙江', '威海银行': '山东', '湖州银行': '浙江', '绍兴银行': '浙江', '金华银行': '浙江',
          '泉州银行': '福建', '洛阳银行': '河南', '大同银行': '山西', '鞍山银行': '辽宁', '营口银行': '辽宁'}


# 2026-12-28 周老师抓包昆仑银行错归上海后固化：显式总部/机构归属扩充表（总行口径无省/市地名时权威取省）。
# 严禁再靠"默认上海"兜底：查不到一律返回 (None, None) 并由上板层/部署层拦截。
ORG_HQ_EXTRA = {
    # 板上纠错与显式锁定（防再走默认兜底）
    '昆仑银行': '北京', '徽商银行': '安徽', '汉口银行': '湖北', '龙江银行': '黑龙江', '长安银行': '陕西',
    '中信银行': '北京', '浦发银行': '上海', '浦东发展银行': '上海', '平安银行': '广东', '招商银行': '广东',
    '广发银行': '广东', '浙商银行': '浙江', '华夏银行': '北京', '民生银行': '北京', '渤海银行': '天津',
    '恒丰银行': '山东', '交银金融科技': '上海', '招商银行信用卡中心': '上海', '九江银行': '江西',
    # 政策性/全国性补充
    '国开行': '北京', '农发行': '北京', '进出口银行': '北京', '国开行': '北京',
    # 华北城商/农商
    '天津银行': '天津', '天津农商银行': '天津', '河北银行': '河北', '唐山银行': '河北', '沧州银行': '河北',
    '邯郸银行': '河北', '廊坊银行': '河北', '张家口银行': '河北', '承德银行': '河北', '秦皇岛银行': '河北',
    '山西银行': '山西', '晋商银行': '山西', '蒙商银行': '内蒙古', '内蒙古银行': '内蒙古', '鄂尔多斯银行': '内蒙古',
    # 东北
    '盛京银行': '辽宁', '大连银行': '辽宁', '锦州银行': '辽宁', '吉林银行': '吉林',
    # 华东城商/农商/民营
    '上海银行': '上海', '华瑞银行': '上海', '江苏银行': '江苏', '江南农商银行': '江苏', '江南农村商业银行': '江苏',
    '紫金农商银行': '江苏', '无锡农商银行': '江苏', '浙江泰隆商业银行': '浙江', '泰隆银行': '浙江',
    '稠州商业银行': '浙江', '稠州银行': '浙江', '民泰商业银行': '浙江', '民泰银行': '浙江', '台州银行': '浙江',
    '网商银行': '浙江', '杭州银行': '浙江', '宁波银行': '浙江', '温州银行': '浙江', '杭州联合银行': '浙江',
    '海峡银行': '福建', '福建海峡银行': '福建', '厦门国际银行': '福建', '江西银行': '江西', '赣州银行': '江西',
    '上饶银行': '江西', '齐鲁银行': '山东', '青岛银行': '山东', '齐商银行': '山东', '临商银行': '山东',
    '潍坊银行': '山东', '烟台银行': '山东', '日照银行': '山东', '东营银行': '山东', '泰安银行': '山东',
    '济宁银行': '山东', '德州银行': '山东', '滨州银行': '山东', '蓝海银行': '山东', '振兴银行': '辽宁',
    # 华中华南
    '中原银行': '河南', '郑州银行': '河南', '湖北银行': '湖北', '武汉农商银行': '湖北', '众邦银行': '湖北',
    '湖南银行': '湖南', '三湘银行': '湖南', '南粤银行': '广东', '广东南粤银行': '广东', '微众银行': '广东',
    '深圳农商银行': '广东', '东莞农商银行': '广东', '北部湾银行': '广西', '广西北部湾银行': '广西', '桂林银行': '广西',
    '柳州银行': '广西', '海南银行': '海南', '客商银行': '广东', '华通银行': '福建',
    # 西南西北
    '四川银行': '四川', '四川天府银行': '四川', '天府银行': '四川', '绵阳银行': '四川', '宜宾银行': '四川',
    '新网银行': '四川', '富民银行': '重庆', '三峡银行': '重庆', '贵州银行': '贵州', '贵阳银行': '贵州',
    '富滇银行': '云南', '红塔银行': '云南', '西安银行': '陕西', '秦农银行': '陕西', '甘肃银行': '甘肃',
    '兰州银行': '甘肃', '青海银行': '青海', '宁夏银行': '宁夏', '石嘴山银行': '宁夏', '新疆银行': '新疆',
    '乌鲁木齐银行': '新疆', '西藏银行': '西藏',
}

# 全国地级市→省补充表（补原 city_map 未含的常见地市，如抚州/九江/常州/台州等）
EXTRA_CITY_PROV = {
    '抚州':'江西','九江':'江西','赣州':'江西','上饶':'江西','宜春':'江西','吉安':'江西','景德镇':'江西','萍乡':'江西','鹰潭':'江西',
    '常州':'江苏','南通':'江苏','徐州':'江苏','盐城':'江苏','扬州':'江苏','镇江':'江苏','泰州':'江苏','淮安':'江苏','宿迁':'江苏','连云港':'江苏',
    '台州':'浙江','丽水':'浙江','衢州':'浙江','舟山':'浙江','义乌':'浙江',
    '蚌埠':'安徽','马鞍山':'安徽','安庆':'安徽','滁州':'安徽','阜阳':'安徽','宿州':'安徽','六安':'安徽',
    '漳州':'福建','莆田':'福建','宁德':'福建','三明':'福建','南平':'福建','龙岩':'福建',
    '淄博':'山东','临沂':'山东','德州':'山东','聊城':'山东','滨州':'山东','泰安':'山东','东营':'山东','日照':'山东','菏泽':'山东','枣庄':'山东',
    '平顶山':'河南','开封':'河南','新乡':'河南','南阳':'河南','许昌':'河南','安阳':'河南','焦作':'河南','信阳':'河南','周口':'河南','驻马店':'河南',
    '宜昌':'湖北','襄阳':'湖北','荆州':'湖北','黄石':'湖北','十堰':'湖北','孝感':'湖北','黄冈':'湖北','咸宁':'湖北',
    '株洲':'湖南','湘潭':'湖南','衡阳':'湖南','岳阳':'湖南','常德':'湖南','郴州':'湖南','益阳':'湖南',
    '桂林':'广西','柳州':'广西','梧州':'广西','北海':'广西','玉林':'广西','百色':'广西','贵港':'广西','钦州':'广西',
    '三亚':'海南','绵阳':'四川','德阳':'四川','宜宾':'四川','南充':'四川','泸州':'四川','乐山':'四川','达州':'四川','自贡':'四川','眉山':'四川','广元':'四川','攀枝花':'四川',
    '遵义':'贵州','安顺':'贵州','毕节':'贵州','曲靖':'云南','玉溪':'云南','大理':'云南','丽江':'云南',
    '宝鸡':'陕西','咸阳':'陕西','榆林':'陕西','渭南':'陕西','延安':'陕西','汉中':'陕西','安康':'陕西',
    '天水':'甘肃','酒泉':'甘肃','张掖':'甘肃','武威':'甘肃','平凉':'甘肃','庆阳':'甘肃',
    '西宁':'青海','海东':'青海','石嘴山':'宁夏','吴忠':'宁夏','中卫':'宁夏',
    '克拉玛依':'新疆','哈密':'新疆','昌吉':'新疆','伊犁':'新疆','喀什':'新疆',
    '包头':'内蒙古','赤峰':'内蒙古','通辽':'内蒙古','呼伦贝尔':'内蒙古','乌兰察布':'内蒙古','巴彦淖尔':'内蒙古','乌海':'内蒙古',
    '抚顺':'辽宁','本溪':'辽宁','丹东':'辽宁','辽阳':'辽宁','盘锦':'辽宁','铁岭':'辽宁','朝阳':'辽宁','葫芦岛':'辽宁','阜新':'辽宁',
    '四平':'吉林','延边':'吉林','延吉':'吉林','松原':'吉林','白城':'吉林','通化':'吉林',
    '大庆':'黑龙江','齐齐哈尔':'黑龙江','牡丹江':'黑龙江','佳木斯':'黑龙江',
}

def geo(company):
    """判定顺序：省名 → 城市表（合并全国地级市）→ ORG_HQ（含扩充总部表）子串匹配 → (None, None) 未识别。
    红线（2026-12-28）：严禁默认返回上海；未识别返回 (None, None)，上板暂缓、health_check/safe_deploy 拒过。"""
    c = company or ''
    try:
        import org_province_resolver as _opr
        _mo = _opr.manual_override(c)
        if _mo in PROVINCE_REGION:
            return PROVINCE_REGION[_mo], _mo
    except Exception:
        pass
    for prov, region in PROVINCE_REGION.items():
        if prov in c:
            return region, prov
    city_map = {'青岛': '山东', '宁波': '浙江', '温州': '浙江', '苏州': '江苏', '南京': '江苏', '无锡': '江苏',
                '唐山': '河北', '保定': '河北', '廊坊': '河北', '邢台': '河北', '大连': '辽宁', '沈阳': '辽宁',
                '长春': '吉林', '哈尔滨': '黑龙江', '厦门': '福建', '福州': '福建', '泉州': '福建',
                '济南': '山东', '潍坊': '山东', '烟台': '山东', '威海': '山东', '济宁': '山东',
                '郑州': '河南', '长沙': '湖南', '武汉': '湖北', '成都': '四川', '重庆': '重庆', '贵阳': '贵州',
                '昆明': '云南', '西安': '陕西', '兰州': '甘肃', '乌鲁木齐': '新疆', '拉萨': '西藏',
                '深圳': '广东', '广州': '广东', '东莞': '广东', '佛山': '广东', '珠海': '广东',
                '合肥': '安徽', '芜湖': '安徽', '南昌': '江西', '南宁': '广西', '海口': '海南',
                '太原': '山西', '呼和浩特': '内蒙古', '嘉兴': '浙江', '绍兴': '浙江', '湖州': '浙江',
                '金华': '浙江', '杭州': '浙江', '商丘': '河南', '洛阳': '河南', '鞍山': '辽宁', '营口': '辽宁'}
    for k, v in EXTRA_CITY_PROV.items():
        city_map.setdefault(k, v)
    # 城市优先按长词匹配（如"呼和浩特"优先于"浩特"类，以及"石嘴山"优先于"山"）
    for city in sorted(city_map, key=len, reverse=True):
        if city in c:
            prov = city_map[city]
            return PROVINCE_REGION[prov], prov
    merged_hq = dict(ORG_HQ)
    for k, v in ORG_HQ_EXTRA.items():
        merged_hq.setdefault(k, v)
    # 先精确匹配全名，再按 key 长度从长到短做子串匹配（防'中国银行'截胡'中国人民银行'类）
    if c in merged_hq:
        prov = merged_hq[c]
        return PROVINCE_REGION[prov], prov
    for name in sorted(merged_hq, key=len, reverse=True):
        if name in c:
            prov = merged_hq[name]
            return PROVINCE_REGION[prov], prov
    try:
        import org_province_resolver as _opr2
        _cp = _opr2.cached_prov(c)
        if _cp in PROVINCE_REGION:
            return PROVINCE_REGION[_cp], _cp
    except Exception:
        pass
    return None, None

def norm_tags(s):
    ts = [t for t in re.split(r'[,，、;；\s]+', s or '') if t]
    bad = [t for t in ts if t not in VALID_TAGS]
    return [t for t in ts if t in VALID_TAGS][:3], bad

def norm_rec(name, rec, suggestion):
    r = (rec or suggestion or '').strip()
    if r not in REC_MAP:
        r = '可关注' if any(k in name for k in ('外包', '驻场', '人力', '维保', '运维')) else '建议投标'
    return REC_MAP[r]

def load_board(root):
    html = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    m = re.search(r'(<script type="application/json" id="tender-data">)(.*?)(</script>)', html, re.S)
    return html, m, json.loads(m.group(2))

def save_board(root, html, m, data):
    block = m.group(1) + '\n' + json.dumps(data, ensure_ascii=False, indent=2) + '\n' + m.group(3)
    open(os.path.join(root, 'index.html'), 'w', encoding='utf-8').write(html[:m.start()] + block + html[m.end():])

def fetch_contact(url, timeout=20):
    """补链（时间盒）：千里马走 ql_vip_fetch 登录态；其余裸 GET 正则提电话。失败返回 ''。"""
    if not url:
        return ''
    try:
        if 'qianlima.com' in url:
            bid = re.search(r'bid-(\d+)', url)
            if not bid:
                return ''
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ql_vip_fetch.py'),
                                bid.group(1)], capture_output=True, text=True, timeout=timeout + 40)
            try:
                res = json.load(open('/tmp/ql_vip_result.json'))
                items = res if isinstance(res, list) else res.get('items', [])
                for it in items:
                    c = (it.get('contact') or '').strip()
                    if c and c not in ('公告未披露', '-'):
                        return c
            except Exception:
                pass
            return ''
        import urllib.request
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15'})
        txt = urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', errors='ignore')
        phones = re.findall(r'(?:电话|联系|咨询)[^<>]{0,30}?((?:0\d{2,3}-?)?\d{7,8}|1[3-9]\d{9})', txt)
        if phones:
            return '联系电话 ' + phones[0]
    except Exception:
        pass
    return ''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--batch', required=False)
    ap.add_argument('--decisions', default='[]')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--no-fetch', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    root = a.root
    decisions = json.loads(a.decisions)
    fixes, now = [], datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    tick('防串台核对')
    pend_path = os.path.join(root, 'pending_candidates.json')
    items = json.load(open(pend_path))
    by_no = {}
    for it in items:
        if it.get('batch_date') == a.batch or str(it.get('date') or '') == a.batch or True:
            by_no.setdefault(it.get('push_no'), it)  # 同批 push_no 唯一（每批从 1 编号，台账按批隔离靠顺序）
    todo, skip, withdraw = [], [], []
    # 本批 = 最近一批连续待确认？不：按 batch 字段精确匹配
    batch_items = [it for it in items if it.get('status') == '待确认' and str(it.get('batch') or it.get('date') or '') == a.batch]
    if not batch_items:
        batch_items = [it for it in items if it.get('status') == '待确认']
        if batch_items:
            fixes.append(f'台账无 batch={a.batch} 标记，按全部待确认{len(batch_items)}条执行')
    bmap = {it['push_no']: it for it in batch_items}
    for d in decisions:
        it = bmap.get(d['push_no'])
        if it is None:
            if d['push_no'] in {x.get('push_no') for x in items}:
                skip.append(d['push_no']); continue
            fixes.append(f"push_no {d['push_no']} 不存在于台账，忽略"); continue
        if d['decision'] == '纳入':
            todo.append((d, it))
        else:
            if it.get('status') == '纳入':
                withdraw.append((d, it))
            else:
                it['status'] = '不纳入'; it['decided_at'] = now
                it['decision'] = f"【候选决策 {a.batch}】{d['push_no']}不纳入"
    tick('公告补链')
    if not a.no_fetch:
        todo_fetch = [(d, it) for d, it in todo if (it.get('contact') or '').strip() in ('', '-')]
        ql_bids, other = [], []
        for d, it in todo_fetch:
            u = it.get('url', '')
            m_bid = re.search(r'bid-(\d+)', u) if 'qianlima.com' in u else None
            if m_bid:
                ql_bids.append((d, it, m_bid.group(1)))
            else:
                other.append((d, it))
        # 千里马合并一次登录抓取（ql_vip_fetch 支持多 bid）
        if ql_bids:
            try:
                r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ql_vip_fetch.py')]
                                   + [b for _, _, b in ql_bids], capture_output=True, text=True, timeout=150)
                res = json.load(open('/tmp/ql_vip_result.json'))
                items_res = res if isinstance(res, list) else res.get('items', [])
                by_bid = {str(x.get('bid')): (x.get('联系方式') or x.get('contact') or '').strip() for x in items_res}
                for d, it, bid in ql_bids:
                    c = by_bid.get(str(bid), '')
                    if c in ('公告未披露', '-'):
                        c = ''
                    it['contact'] = c or '【联系方式待补】'
                    if not c:
                        fixes.append(f"push {d['push_no']} 千里马联系方式未取到，挂待补")
            except Exception as e:
                for d, it, _ in ql_bids:
                    it['contact'] = '【联系方式待补】'
                fixes.append(f'千里马批量补链失败({str(e)[:80]})，{len(ql_bids)}条挂待补')
        # 其他源 4 线程并发裸取（单条≤20s）
        if other:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=4) as ex:
                results = list(ex.map(lambda t: fetch_contact(t[1].get('url', '')), other))
            for (d, it), c in zip(other, results):
                it['contact'] = c or '【联系方式待补】'
                if not c:
                    fixes.append(f"push {d['push_no']} 联系方式两跳未取到，挂待补")
    tick('上板改数据')
    html, m, data = load_board(root)
    ps = data['projects']
    max_id = max([p['id'] for p in ps], default=0)
    adopted_ids = []
    _prov_state = {'q': 0, 'ask': []}
    for d, it in todo:
        src = it
        budget, sink = '-', []
        if src.get('budget') and src['budget'] != '-':
            b = str(src['budget']) + ('元' if str(src['budget']).endswith('万') else '')  # 2026-12-12 修复：送审台账 budget 为 int 时 TypeError，先 str() 归一
            nb = normalize_budget(b, sink)
            if nb != '-':
                budget = nb
        tags, bad = norm_tags(d.get('tags') or src.get('tags'))
        if bad:
            fixes.append(f"push {d['push_no']} 越界标签被规范: {'、'.join(bad)}")
        if not tags:
            tags = ['其他']
        comp = normalize_company((src.get('company') or '').strip())
        assert '股份有限公司' not in comp and '有限责任公司' not in comp and not comp.endswith('有限公司'), f'公司归一未净: {comp}'
        proj = (src.get('project') or '').strip()
        rec = norm_rec(proj, d.get('rec'), src.get('suggestion'))
        region, province = geo(comp)
        if not province:
            try:
                import org_province_resolver as _opr3
                prov2 = _opr3.resolve(comp, project=proj, allow_query=(_prov_state['q'] < _opr3.MAX_AUTO_PER_BATCH))
                _prov_state['q'] += 1
            except Exception as _e:
                prov2 = None
                fixes.append(f'省份自动核查异常: {str(_e)[:60]}')
            if prov2 and prov2 in PROVINCE_REGION:
                region, province = PROVINCE_REGION[prov2], prov2
            else:
                skip.append(d['push_no'])
                fixes.append(f"push {d['push_no']} 天眼查核查后省份仍不明，已挂'请周老师指定省份'队列并暂缓上板: {comp}")
                _prov_state['ask'].append({'company': comp, 'project': proj[:40], 'push_no': d['push_no']})
                continue
        # 查重（2026-12-04 修复：整批中断→单条跳过+说明；"（二次）/（第二次）"为新一轮采购，
        # 与首轮并行保留是既定先例（北京银行掌上银行家先例），不算重复）
        # 2026-12-14 修复：先剥招标单位名前缀再取 core。宁银理财案例——
        # 新条目「宁银理财有限责任公司 2026年AI智能体平台项目」 vs 板上「2026年AI智能体平台项目供应商二次征集」，
        # 带前缀取 core 导致互不含、查重漏命中（同公告双通道标题不一致上板两条，周老师抓包）。
        # 2026-12-14 修复（宁银理财双通道同公告漏命中事故）：比对前先剥招标单位名前缀
        # 及法人后缀，再双向包含（≥6字），消除「带不带公司名前缀」标题差异造成的漏判。
        _LEGAL_TAILS = ('有限责任公司', '股份有限公司', '有限公司', '集团', '公司')
        def _strip_comp(name, comp):
            n = re.sub(r'\s+', '', name or '')
            c = re.sub(r'\s+', '', comp or '')
            if c and n.startswith(c):
                n = n[len(c):]
                for _suf in _LEGAL_TAILS:
                    if n.startswith(_suf):
                        n = n[len(_suf):]
                        break
            return n
        _pp = _strip_comp(proj, comp)
        core = _pp[:12]
        core_base = re.sub(r'(（|\()?(二次|第二次)(）|\))?$', '', core)
        is_second = ('二次' in proj) or ('第二次' in proj)
        dup = False
        for _p in ps:
            _bp = _strip_comp(_p['project'], _p.get('company') or '')
            if len(core_base) >= 6 and len(_bp) >= 6 and (core_base in _bp or _bp in _pp):
                dup = True
                break
        if dup and not is_second:
            it['status'] = '不纳入'
            it['decision'] = f"【候选决策 {a.batch}】{d['push_no']}不纳入（系统查重：板上已有相似项目，自动降级不入）"
            it['decided_at'] = now
            skip.append(d['push_no'])
            fixes.append(f"push {d['push_no']} 板上已有相似项目，自动按不纳入跳过: {proj[:24]}")
            continue
        max_id += 1
        overview = (f"{comp}{proj}{src.get('method') or ''}，预算{'未披露' if budget == '-' else budget}；"
                    f"截止{src.get('deadline')}。采购内容：{proj}。")
        ps.append({'id': max_id, 'company': comp, 'project': proj, 'overview': overview,
                   'budget': budget, 'deadline': src.get('deadline') or '-',
                   'method': src.get('method') or '其他', 'contact': (src.get('contact') or '').strip() or '【联系方式待补】',
                   'region': region, 'province': province, 'tags': tags, 'rec': rec,
                   'url': src.get('url') or '', 'source': normalize_source(src.get('source') or ''), 'date': a.batch})
        it['status'] = '纳入'; it['board_id'] = max_id; it['decided_at'] = now
        it['tags'] = '、'.join(tags); it['suggestion'] = rec
        it['decision'] = f"【候选决策 {a.batch}】{d['push_no']}纳入"
        adopted_ids.append(max_id)
    for d, it in withdraw:
        ps[:] = [p for p in ps if p['id'] != it.get('board_id')]
        it['status'] = '待确认'; it['note'] = '已撤回（组件误触反向）'; it.pop('board_id', None)
        fixes.append(f"push {d['push_no']} 撤回：已从板上撤下")
    ps.sort(key=sort_key)
    data['total'] = len(ps)
    # 2026-12-19 固化：决策执行路径自带日期刷新——晨任务缺席/延迟时（12-19 实证：05:47
    # 未触发，板上 date 停留前一日，用户看到"未见更新"），决策部署必须顺手把 date/timePeriod
    # 修正为当天，不再依赖晨任务单一来源（无锚正则禁令：走 JSON 解析改写，不碰其他文本）。
    _now = datetime.datetime.now()
    _today = f'{_now.year}年{_now.month:02d}月{_now.day:02d}日'.replace('月0', '月').replace('年0', '年')
    _today = f'{_now.year}年{_now.month}月{_now.day}日'
    _tp = '上午' if _now.hour < 12 else '下午'
    _old_dt = (data.get('date'), data.get('timePeriod'))
    if data.get('date') != _today or data.get('timePeriod') != _tp:
        data['date'] = _today
        data['timePeriod'] = _tp
        fixes.append(f'看板日期刷新 {_old_dt[0]} {_old_dt[1]}→{_today} {_tp}（决策路径自愈）')
    save_board(root, html, m, data)
    # 2026-12-04 "组件又显示陈旧待确认"事故固化：台账回写必须先于 build_decide_page——
    # 决策页/晨报 Widget 脸的候选表与徽标都读 pending_candidates.json，旧顺序（部署后才回写）
    # 必然把已决策的 14 条重新烘焙上脸（12-03、12-04 两次同因事故）。
    tick('台账回写')
    json.dump(items, open(pend_path, 'w'), ensure_ascii=False, indent=2)
    tick('部署验证')
    deployed = False
    widget_ok = False
    version = ''
    if not a.dry:
        r = subprocess.run([sys.executable, 'bump_version.py'], cwd=root, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            fixes.append('bump_version 失败: ' + (r.stderr or '')[:200])
        # 版本号取自 bump 输出（"新版本: vXXX"只出现在 bump_version.py 输出里，safe_deploy
        # 步骤4只打 "版本: vXXX"——旧正则搜 safe_deploy 输出恒不匹配，version 恒空串，
        # 连带 widget_ok 误报 false，12-17 实证根治）
        mv = re.search(r'新版本: (v\d+)', r.stdout)
        version = mv.group(1) if mv else ''
        # bump 先于烘焙：脸/决策页上的"看板 vXXX"必须是部署后的新版本（旧顺序脸永远滞后一版）
        r = subprocess.run([sys.executable, 'build_decide_page.py'], cwd=root, capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            fixes.append('decide.html/组件重建失败（禁止带病部署）: ' + (r.stderr or r.stdout or '')[-300:])
            print('__ARTIFACT__' + json.dumps({'错误': 'build_decide_page 失败', '修正说明': fixes}, ensure_ascii=False))
            sys.exit(3)
        r = subprocess.run(['bash', 'safe_deploy.sh'], cwd=root, capture_output=True, text=True, timeout=900)
        deployed = '部署完成并已验证' in r.stdout
        if not deployed:
            fixes.append('部署未通过线上核验: ' + (r.stdout or '')[-200:])
        # 部署后复读组件脸（幂等重烘焙一次再断言）：版本与待确认数必须与事实一致，不一致即失败上报
        chk = subprocess.run([sys.executable, 'tools/refresh_morning_widget.py'], cwd=root, capture_output=True, text=True, timeout=120)
        face = ''
        fw = '/Users/zhouhq/Library/Application Support/kimi-desktop/daimon-share/daimon/agents/main/blueprint/widgets/widget_8fb97907-f189-4d86-9e4f-f177f5079ec8/workspace/index.html'
        if os.path.exists(fw):
            face = open(fw, encoding='utf-8').read()
        n_pend_now = len([x for x in items if x.get('status') == '待确认'])
        face_v = re.search(r'看板 (v\d+)', face)
        face_bad = ''
        if chk.returncode != 0:
            face_bad = '组件重烘焙失败: ' + (chk.stderr or chk.stdout)[-200:]
        elif not (face_v and face_v.group(1) == version):
            face_bad = f'组件脸版本 {face_v.group(1) if face_v else "?"} ≠ 部署版 {version}'
        elif f'需确认 {n_pend_now} 项' not in face and '今日无待确认候选' not in face:
            face_bad = f'组件脸徽标与待确认数 {n_pend_now} 不符'
        if face_bad:
            fixes.append(face_bad)
        widget_ok = not face_bad
    else:
        version = 'dry-run'
        widget_ok = True
    tick('汇报留痕')
    report = (f"\n## {a.batch} 批次决策执行（decide_exec 一键执行器 {now}）\n"
              f"- 纳入 {len(adopted_ids)} 条（board_id {adopted_ids}）/ 不纳入 {len(decisions) - len(todo) - len(withdraw)} 条"
              f" / 跳过 {skip} / 撤回 {len(withdraw)}；版本 {version}；deployed={deployed}\n"
              + (f"- 修正说明：{'；'.join(fixes)}\n" if fixes else ""))
    with open(os.path.join(root, 'reports/最新执行汇报.md'), 'a', encoding='utf-8') as f:
        f.write(report)
    stage_done()
    artifact = {'纳入': adopted_ids, '不纳入': [d['push_no'] for d in decisions if d['decision'] != '纳入' and d['push_no'] not in [w[0]['push_no'] for w in withdraw]],
                '跳过': skip, '撤回': [w[0]['push_no'] for w in withdraw],
                'version': version, 'deployed': deployed, 'widget_ok': widget_ok,
                'ask_user_province': _prov_state['ask'],
                'stage_ms': {k: v for k, v in STAGE.items() if not k.startswith('_')},
                '修正说明': '；'.join(fixes) if fixes else '无'}
    print('__ARTIFACT__' + json.dumps(artifact, ensure_ascii=False))

def selftest():
    """离线自测：/tmp 构造假工作区，全链路（不落盘部署）断言。"""
    import tempfile, shutil
    root = tempfile.mkdtemp(prefix='dz_test_')
    data = {'version': 'v1', 'date': '2026-12-03', 'total': 2, 'projects': [
        {'id': 1, 'company': '北京银行', 'project': '存量项目甲系统建设', 'overview': 'x', 'budget': '10万元',
         'deadline': '2026-12-20', 'method': '公开招标', 'contact': '张三 010-1234', 'region': '华北', 'province': '北京',
         'tags': ['公司金融'], 'rec': '⭐ ★★☆ 建议投标', 'url': 'https://a', 'source': '千里马招标网', 'date': 'x'},
        {'id': 2, 'company': '宁波银行', 'project': '存量项目乙平台建设', 'overview': 'x', 'budget': '-',
         'deadline': '2026-12-21', 'method': '竞争性磋商', 'contact': '-', 'region': '华东', 'province': '浙江',
         'tags': ['渠道系统'], 'rec': '👀 ★☆☆ 可关注', 'url': 'https://b', 'source': '快查', 'date': 'x'}]}
    html = '<html><head></head><body><script type="application/json" id="tender-data">' + json.dumps(data) + '</script></body></html>'
    open(os.path.join(root, 'index.html'), 'w', encoding='utf-8').write(html)
    os.makedirs(os.path.join(root, 'reports'))
    pend = [
        {'push_no': 1, 'company': '中信银行成都分行', 'project': '成都分行资金监管系统开发项目', 'budget': '85.50万',
         'deadline': '2026-12-15', 'method': '竞争性磋商', 'contact': '', 'tags': '公司金融', 'suggestion': '建议投标',
         'url': 'https://c', 'source': '快查', 'status': '待确认', 'date': '2026-12-03', 'batch': '2026-12-03'},
        {'push_no': 2, 'company': '建信信托', 'project': '建信信托运营外包服务采购', 'budget': '-',
         'deadline': '2026-12-16', 'method': '公开招标', 'contact': '李四 021-5678', 'tags': '人力外包、资产管理',
         'suggestion': '', 'url': 'https://d', 'source': '快查', 'status': '待确认', 'date': '2026-12-03', 'batch': '2026-12-03'},
        {'push_no': 3, 'company': '徽银理财', 'project': '徽银理财估值系统建设项目', 'budget': '200万',
         'deadline': '2026-12-17', 'method': '公开招标', 'contact': '', 'tags': '数据平台', 'suggestion': '建议投标',
         'url': 'https://e', 'source': '快查', 'status': '纳入', 'date': '2026-12-02', 'batch': '2026-12-02'}]
    json.dump(pend, open(os.path.join(root, 'pending_candidates.json'), 'w'), ensure_ascii=False)
    dec = json.dumps([{'push_no': 1, 'decision': '纳入', 'tags': '公司金融、信创', 'rec': '建议投标'},
                      {'push_no': 2, 'decision': '纳入'},
                      {'push_no': 3, 'decision': '不纳入'}], ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.abspath(__file__), '--batch', '2026-12-03',
                        '--decisions', dec, '--dry', '--no-fetch', '--root', root],
                       capture_output=True, text=True)
    assert '__ARTIFACT__' in r.stdout, r.stdout + r.stderr
    art = json.loads(r.stdout.split('__ARTIFACT__')[1])
    assert art['纳入'] == [3, 4] and art['跳过'] == [3] and art['deployed'] is False, art
    html2, _, d2 = load_board(root)
    assert d2['total'] == 4 and sorted(p['id'] for p in d2['projects']) == [1, 2, 3, 4]
    by_id = {p['id']: p for p in d2['projects']}
    p3, p4 = by_id[3], by_id[4]
    assert p3['company'] == '中信银行成都分行' and p3['budget'] == '85.50万元' and p3['region'] == '西南' and p3['province'] == '四川'
    assert p4['rec'] == '👀 ★☆☆ 可关注' and p4['tags'] == ['人力外包', '资产管理']  # 无建议+外包→强制可关注
    p2 = json.load(open(os.path.join(root, 'pending_candidates.json')))
    st = {x['push_no']: x['status'] for x in p2}
    # push3 属旧批已纳入 → 跳过且状态不变；1/2 本批纳入
    assert st[1] == '纳入' and st[2] == '纳入' and st[3] == '纳入', st
    print('SELFTEST PASS', json.dumps(art['stage_ms'], ensure_ascii=False))
    shutil.rmtree(root)

if __name__ == '__main__':
    main()
