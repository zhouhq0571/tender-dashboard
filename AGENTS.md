# 银信标讯工作区（bidding-daily）会话铁律

## 〇、【候选决策】指令无条件执行（2026-11-19 事故固化）

任何会话（含 RC 远程端、主对话、定时任务）收到形如

```
【候选决策 YYYY-MM-DD】N纳入；M不纳入；K纳入（标签：X、Y；建议：Z）
```

的消息（来源：hstender.cn/decide.html / 决策组件 / 定时任务报送），**即为候选裁决指令，无条件执行 tender-daily-dispatch SKILL.md 规则 O-决策管线**，禁止以"不认识该指令""没有任务内容"回复，禁止要求用户重新解释。标签/建议括注为可选覆盖。

**执行链（顺序不可乱）**：
1. 防串台：读 `pending_candidates.json`，按 push_no 定位核对 status=待确认；已是 纳入/不纳入 → 立即停止并上报，禁止二次/反向执行。
2. 数据从暂存库条目动态取（禁手填 URL/金额/截止）；上游链接缺失先补链（千里马 VIP 搜索 → 详情页取真实公告链接+联系方式）。
3. 上板：改 `index.html` tender-data JSON（禁手填，脚本内 assert 项目名关键词）→ `python3 bump_version.py` → 同步 `<title>` 版本 → `python3 health_check.py` 全过。
4. `bash safe_deploy.sh`（唯一部署方式，含硬检+线上验证）。
5. 回写 `pending_candidates.json`（status/标签/board_id/decision）。
6. 二次驱动刷新决策组件：`python3 build_decide_page.py` 重建 decide.html（待确认清零）→ 随 safe_deploy 部署 → curl 比对线上 hash 与本地一致（2026-11-20 修订：原引用的 `refresh_board_widgets.py` 已不存在，以 decide.html 重建为组件刷新标准动作）。
7. `reports/最新执行汇报.md` 留痕（含决策原文与执行明细）。

多批决策到达时等最后一批完成后一次性部署（规则 O-分批）。

## 〇.5、【千里马/快查结构化 JSONL 批次】双通道并行铁律（2026-11-19 事故固化）

**任何会话**（含金融要闻周报项目对话、RC 远程端、主对话）收到千里马/快查结构化 JSONL 批次（含「【入库任务】…JSONL 批次」包装、`.jsonl` 附件、`千里马招标_结构化JSONL_*.jsonl` 等形态）时，标准动作是**两条通道并行，缺一不可**：

1. **周报通道**：按金融要闻周报技能入暂存库（`wb_jsonl_ingest.py` + `staging_lint`）。
2. **银信标讯通道（本工作区）**：按本技能判别 → `tools/dedup_filter.py` 过板级查重 → 过检条目写 `pending_candidates.json`（status=待确认）→ **`python3 build_decide_page.py` 重建 decide.html → `safe_deploy.sh` 部署** → 请周老师在 https://hstender.cn/decide.html 点选生成指令。禁止只跑通道①忘记通道②（2026-11-19 23:50 事故：漏发候选表被批）；**禁止用 Markdown 表代替决策组件送审**（2026-11-20 00:01 被批：decide.html 组件已是钦定交互，Markdown 表仅作留痕附件）。

收到批次后先自查一句："候选表发出去了吗？"没发就是没做完。

**过滤口径红线（2026-11-20 00:09 事故固化）**：上游 JSONL 的 `is_fin_inst` 是**周报通道宽口径**（持牌即真，含保险/证券/基金/期货），**银信标讯通道不得直接采信**。本通道送审前必须逐条过 SKILL.md 步骤2.5：条件1 招标单位仅限银行（含农信/农商行）/银行理财子/信托公司/银行系金科四类；条件2 业务范围+排除表（信贷/支付清算/核心/纯硬件/纯数据库软件采购/纯基础设施平台等关键词硬排除，不可主观放宽）。不过滤就送审视为事故。

## ①、日常记忆文件

- 完整规则与事故史见 `CRITICAL_MEMORY.md`（本目录），执行任何管线前先读相关条目。
- 部署唯一方式 `safe_deploy.sh`（或 deploy.sh），禁止手动 git push。

## ②、事故年鉴（2026-11-19~20 复盘沉淀，周老师"低级问题超出预期"批评后建）

| # | 事故 | 根因 | 固化位置 |
|---|---|---|---|
| 1 | 11-19 23:50 千里马 JSONL 批次漏跑银信标讯送审通道 | 技能层从未定义"收到结构化 JSONL 批次"的双通道触发链 | 本文件 〇.5 节 + SKILL.md 触发条件 |
| 2 | 11-20 00:01 用 Markdown 表代送审 | 前晚修复写入"生成候选表发送"被机械执行，忘了 decide.html 组件已是钦定交互 | 本文件 〇.5 节（禁 Markdown 代送审） |
| 3 | 11-20 00:09 保险/证券/基金/期货条目混入送审 | 直接信上游 is_fin_inst（周报宽口径），未逐步骤2.5；机构范围规则只写在文档无代码消费 | `config.company_board_scope` + validate/safe_deploy/sweep/wb_board_candidates 四线挂载 |
| 4 | 11-20 00:09 纯数据库采购/DNS设备/存储硬件/云平台授权混入送审 | 同上：业务排除表未代码化消费 | 同上（业务排除词表后续 likewise 代码化，见 SKILL 步骤2.5） |
| 5 | 11-20 00:31 网页版 decide 与侧栏组件交互不一致 | 两份 UI 各自演进，无同源契约 | decide.html 已重写为组件同款表格（build_decide_page.py 与 refresh_board_widgets.py 决策表列序一致：编号/单位·项目/预算/截止/标签/建议/决策） |
| 6 | 11-20 00:31 免密 30 分钟从未生效 | dek 存 base64、恢复按 hex 解析，必然失败 | build_decide_page.py GATE_JS hexE 修复 + Playwright 回归 |
| 7 | 11-20 序号 16 起引困惑 | push_no 全局递增无说明 | decide 页 tip 已注明"编号为台账全局递增编号" |
| 8 | 12-04 决策页垂直滚动时左冻结列与右侧字段不同步 | `.tbl-wrap{overflow-x:auto}` 使 overflow-y 计算为 auto，wrap 成游离滚动容器，Chrome 把 sticky 单元格丢异步合成层逐帧滞后；`.foot{position:sticky}` 参照系错乱悬浮表格中部 | 改"容器内滚动"标准模式：wrap 限高 `max-height:calc(100dvh-215px)`（手机 -250px）+ `overflow:auto`，foot 改静态常显；Playwright 双端滚动采样 maxDiff=0 实证 |
| 8 | 11-23 12:45 decide/晨报显示 74 项·待决策 10，与板上 81·0 双失真 | 决策管线上板后从不回写 latest_meta.json，单一 stale 真源污染全部 meta 消费方 | `tools/sync_loop_meta.py`（version/total/candidates/added 从 index.html+台账派生）挂载 build_decide_page.py 构建前 + safe_deploy.sh 步骤3.5（凡部署必自愈）；台账新增 decision_date 字段 |
| 9 | 11-23 14:54 侧栏「标讯晨报·决策一体」Widget 仍显示凌晨快照（v439/74/10 候选） | Widget 数据为 05:47 主任务烘焙的静态内嵌，对话决策管线无刷新触发器；修 meta 不触发 Widget 文件重烘焙（与 #8 同型上下层） | `tools/refresh_morning_widget.py`（4 处动态点重烘焙，锚点断言）挂载 build_decide_page.py main()——decide.html 每次重建必联动刷新 Widget，同源同刻 |
| 10 | 11-25 12:49 看板白屏"清零"近 7 小时（v448-v451 连续四版损坏）+ 决策任务假"执行中"206 分钟 | ①凌晨主任务全量重写 HTML 产出 JS 语法损坏文件（try 缺 catch），safe_deploy 文件级检查（hash/字段/正则）发现不了语法错，连过四道部署；②Widget 进度面板只靠 onStatusChange 收口，状态机漏态即永久"执行中"（结果其实已回显） | safe_deploy.sh 新增步骤3.6 **渲染硬闸**（Playwright 实测：无 pageerror+统计=项目数+表格行=项目数，不过即中止部署；v449 反向测试实证拦截）；Widget onDataChange 收结果即强制 stopProgress(true) 兜底 |
| 11 | 12-17 09:59 组件 submit 决策执行"未部署"：步骤3.6 Playwright 缺失静默降级"不阻塞"、步骤3.7 硬失败中止，同一脚本两道闸口径分裂；组件路径（code 执行器 automation_36a68632）python3 无 playwright | 渲染闸用裸 python3 未锚定解释器 | safe_deploy.sh 顶部 PY_RENDER 统一解析（python3→托管 venv 回退），3.6/3.7 共用，解析不到即明确报错；正反测试实证 |
| 12 | 12-17 16:29 组件决策执行二度"未部署"：`bump_version.py` 内 `git fetch` 网络挂起超 60s，被 decide_exec 外层 60s 超时强杀（前次 Playwright 根治后暴露的下一层潜伏缺陷）；且版本号正则误搜 safe_deploy 输出恒得空串，widget_ok 恒误报 false | 裸 git fetch 无超时/快速失败；正则搜错输出流 | bump fetch 20s+BatchMode/ConnectTimeout=8 快速失败降级本地版本；decide_exec bump 超时 120s；版本号改从 bump 输出解析；拟真挂起反向测试 3s 完成；真实执行器空决策端到端跑通 deployed=true（v563） |
**处分（2026-12-17 16:44 周老师裁定）：记大过一次**——根因：12-17 上午向周老师承诺组件路径部署"根治"，当日下午同路径再次"未部署"（事故#12，git fetch 无超时潜伏缺陷，昨日验证未覆盖到）。教训：对周老师承诺"根治"前，必须完成全链路各阶段覆盖验证；承诺口径降级为"已修复 XX 环节并实证，其余环节继续观察"。记入本工作区处分台账。

**处分（2026-11-25 13:02 周老师裁定）：记大过一次**——特级故障（白屏7小时），记入本工作区处分台账，与事故 #10 同档。

| 11 | 12-17 09:59 组件 submit 决策执行"未部署"：步骤3.6 Playwright 缺失静默降级"不阻塞"、步骤3.7 硬失败中止，同一脚本两道闸口径分裂；组件路径（code 执行器 automation_36a68632）python3 无 playwright | 渲染闸用裸 python3 未锚定解释器 | safe_deploy.sh 顶部 PY_RENDER 统一解析（python3→托管 venv 回退），3.6/3.7 共用，解析不到即明确报错；正反测试实证 |
| 12 | 12-17 16:29 组件决策执行二度"未部署"：`bump_version.py` 内 `git fetch` 网络挂起超 60s，被 decide_exec 外层 60s 超时强杀（前次 Playwright 根治后暴露的下一层潜伏缺陷）；且版本号正则误搜 safe_deploy 输出恒得空串，widget_ok 恒误报 false | 裸 git fetch 无超时/快速失败；正则搜错输出流 | bump fetch 20s+BatchMode/ConnectTimeout=8 快速失败降级本地版本；decide_exec bump 超时 120s；版本号改从 bump 输出解析；拟真挂起反向测试 3s 完成；真实执行器空决策端到端跑通 deployed=true（v563） |
**处分（2026-12-17 16:44 周老师裁定）：记大过一次**——根因：12-17 上午向周老师承诺组件路径部署"根治"，当日下午同路径再次"未部署"（事故#12，git fetch 无超时潜伏缺陷，昨日验证未覆盖到）。教训：对周老师承诺"根治"前，必须完成全链路各阶段覆盖验证；承诺口径降级为"已修复 XX 环节并实证，其余环节继续观察"。记入本工作区处分台账。

**事故 #10 根因终审（2026-11-25 13:30 彻查结论）**：非"全量重写 HTML"，而是凌晨主任务日期刷新脚本把正则的**日期锚点丢了**——19/20 日用的是 `re.sub(r'数据更新时间：2026年11月20日 [^<]*', ...)`（带具体日期锚点，只碰静态文本），25 日错写成 `re.sub(r'数据更新时间：[^<]*', ...)`（无锚），该正则吞掉 JS 动态模板行 ``coverEl.textContent = `数据更新时间：${timeStr}` `` 的 `${timeStr}` 及后续代码直到下一个 `<`，把静态日期文本缝进 live JS → 主脚本 SyntaxError（Missing catch or finally after try）→ 整段 JS 不执行 → 白屏。safe_deploy 当时只 curl 查版本号/日期字符串/JSON，不验 JS 语法与渲染 → 坏版照常"验证通过"上线。固化：SKILL.md 新增"无锚正则替换禁令"（必须锚定具体旧日期值或精确字符串 replace，写回后 node --check 自检）。

**教训通则（全工作区生效）**：
- **规则必须代码化**：凡"每次都要判"的口径，只写文档=没写。新增口径同日建消费函数（config.py）并挂 validate/safe_deploy 兜底双保险（本工作区已有先例：简称映射 11-19 失守→normalize_company 代码化）。
- **单文件看板内嵌资源体积闸（2026-11-20 周老师钦定，防"厂商看板签章 1.25MB 内嵌致手机白屏 1 分钟"同类事故）**：单块 base64 >100KB 或单文件总量 >300KB = 违规，必须静态文件外链（展示尺寸小的图禁整图 dataURI 内嵌）。已代码化两处：`health_check.py` check_embedded_bloat（WARN 体检项）+ `safe_deploy.sh` 部署硬检（拒绝部署）；反向测试实证拦截有效。
- **门禁/看板页改动必须 Playwright 无头浏览器真实验证**（登录→免密→点选→生成指令四步全过）后才准汇报，curl/hash 只是部署层证据，不等于用户可见终态（11-16 厂商看板白屏事故同教训，CRITICAL_MEMORY 有档）。
- **上游字段语义不可跨通道混用**：is_fin_inst 是周报宽口径；本看板一切送审/上板以 company_board_scope 为唯一代码真源。
- **招标单位简称通用规律铁律（2026-12-28 固化）**：`normalize_company` 已含中段法人后缀剥离与品牌前缀映射（工行/中行/邮储银行/人行等）及全国通用词替换（`农村商业联合银行`→`农商联合银行`、`农村商业银行`→`农商银行`），严禁只加单地名精确映射应付个案；任何上板/送审 company 必须过 `normalize_company`，`safe_deploy.sh` 与 `health_check.py` 已另挂不依赖该函数的独立硬检兜底（遇"股份有限公司/有限责任公司/农村商业(联合)银行"直接拒部署）。
- **省份归属工商核查与禁默写铁律（2026-12-28 固化）**：`geo()` 严禁把未识别机构兜底成任何省——优先级：①周老师人工 override（`python3 tools/org_province_resolver.py set "机构名" 省份`，最高优先压过显式表）→②显式总部表（`ORG_HQ`/`ORG_HQ_EXTRA`，含昆仑银行办公总部=北京，防被工商注册地新疆带偏）→③省名/全国地级市表→④registry 已核缓存。仍未命中时 `decide_exec` 自动调 `tools/org_province_resolver.py` 查天眼查（`company_search` 核身 creditCode 防串分行 → 工商基本信息 + 年报 `postalAddress`；**办公/通信地优先于注册地**，两者不一致取办公/通信地，仅注册地可解析则标 `tyc_reg_only` 并写缓存永久复用）。天眼查走会员 agent-gw 额度（不扣私人现金），持久日调用硬保护阀 120 次（低于 150 红线）；单批自动外查上限 8 家。仍查不出省份/非大陆主体/超阀：暂缓该条上板保留待确认，写入 `reports/org_province_ask_user.json` 并写入 artifact `ask_user_province` **直接呈周老师指定**，绝不默写。health_check 与 safe_deploy 省份复算遇 None 自动拒部署。
- **快查 403 定性铁律（2026-12-28 实证）**：快查 API 网关 openresty 封 `Python-urllib` 默认 UA 返回 `403 Nginx forbidden`，换浏览器/curl UA 立即 200——**非 IP 封禁、非额度耗尽**（12-25~12-28 晨间误报"额度异常"根因）。`kc_bid_fetch.py` 已固定浏览器 UA + 403 熔断停后续组 + 全组失败退出码 2（杜绝 sweep 把全 403 报成 ok/kept=0）。今后遇 403 必须先换 UA 实测+看响应体再下结论，严禁直接写"额度异常"。

## ③、token 最小化第一原则——脚本化优先（2026-12-03 周老师记大过后固化）

**任何确定性管线（决策执行、入库、部署、回写、汇报等"输入结构化→处理规则明确→输出固定"的全链路），必须写成脚本，模型只许传话（跑命令+回传结果），禁止模型逐步搬砖。** 判断标准：同一件事若第二次做，就必须脚本化。

- 事故档：决策执行器 11-19/12-01 两次"根治"只修表象（超时/重试/轮询），12-03 被抓包单跑 282 万 input token、43 次工具调用、15 分钟——根因是架构违反本原则。decide_exec.py 落地后模型≤2 次调用。
- 新增确定性管线时，先写脚本再配 Automation；Automation prompt 一律"一条命令+回传结果"模式。
- 周老师 2026-12-03 记大过一次；再犯同类（模型搬砖式执行器、无预算裸跑），按下岗与索赔条款执行。

## ④、待裁决上板项目一律走决策组件（2026-12-14 11:01 周老师钦定）

任何来源（JSONL 批次、sweep、直链、unsure 条目）判别后**要上板的在招项目**，凡不能自动定夺的（疑似重复/机构范围 warn/口径 unsure），**一律写入 pending_candidates.json（status=待确认）并重建 decide.html 部署**，由周老师在决策组件点选——禁止只打印/只在汇报里提，防止漏裁决。

- 已代码化：`tools/jsonl_board_filter.py` 对 `company_board_scope` 的 warn 从"静默剔除"改为"转送决策组件"（note 带裁决原因）；block 仍硬剔。判断标准：同一件事第二次做就必须脚本化。
- 消费链：filter/sweep 写 pending → build_decide_page.py → bump_version.py → safe_deploy.sh → 哈希比对；周报侧 unsure 类（不上板的）走另一通道（见周报工作区 AGENTS.md）。

## ⑤、在招库存下限 70 条预警与主动找活铁律（2026-12-28 周老师立规）

1. **水位口径代码化**：正常库存区间 **80–120 条**（`config.BOARD_NORMAL_MIN/MAX`），红线警戒 `config.BOARD_MIN_STOCK = 70`。**低于 70 属异常事件（`low_stock`/`forecast_low`，severity=critical）**：必须先排查主采集通道是否失效（如快查 403 类）、到期集中清理洪峰、决策执行卡死等根因，再强力找活，找活送审目标 ≥25 条/日，补回 ≥80 正常区间方解除；70–79（`below_normal`，warn）继续主动找活；≥80 且 3 天预计不破 70 为 `ok` 解除。
2. **自动挂载**：`tools/stock_guard.py` 的 `compute_stock/attach_to_meta` 已挂进 `tools/sync_loop_meta.py`——每次 `build_decide_page.py` 构建与 `safe_deploy.sh` 部署都会自动刷新 `latest_meta.json` 的 `stock` 字段并写 `reports/stock_alert.json`（零 token）。`stock.need_find_work == True` 即必须执行找活。
3. **主动找活动作（禁止只报警不动手）**：收到预警（含晨间定时任务每次开场先跑 `python3 tools/stock_guard.py check`）后，执行 `python3 tools/stock_guard.py collect --deploy`——非轮换词补充搜 → `dedup_filter` 去重 → `company_board_scope`/`is_bpo`/业务红线预筛 → 千里马 VIP 详情补全截止/预算/联系方式 → 合格且截止晚于当天的条目自动写入 `pending_candidates.json`（status=待确认，source_channel=stock_guard）→ 重建 decide.html 并 safe_deploy 送周老师裁决。找活补搜期间当日送审 KPI 目标：critical 异常期 ≥25 条、偏薄期 ≥20 条；亦可一键跑 `python3 tools/stock_guard.py collect --only-kc --kc-window 14 --deploy` 吃快查宽窗口补源（自带截止/代理联系方式，0 VIP 详情消耗）。库存回到 ≥80 且 forecast 正常方解除。
4. **承诺口径纪律**：不轻诺"根治"；预警触发、补搜产出、送审条数、库存回升均以脚本输出与 `reports/stock_guard_collect_*.json` 实证为准。
