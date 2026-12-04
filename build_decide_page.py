#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-11-19 网页版候选决策页：与决策组件同源（pending_candidates.json），静态托管 hstender.cn/decide.html。
手机浏览器打开→点选→生成决策指令→一键复制→粘贴到 Kimi 项目对话执行。零服务端、零凭据。
由每次 safe_deploy 前手动/管线调用刷新；部署范围由 safe_deploy.sh git add 纳入。

11-19 登录界面改版：抄金融IT厂商中标看板登录作业（周老师钦定，以后同类外网加密登录页一律按此模板）——
深色渐变门禁背景 + 白卡（右上个人签章 seal.gif dataURI）+ 姓名/密码双字段（别名 周红青=周老师）+
同一设备 30 分钟免密会话（localStorage 存 DEK+时间戳）+ 连错 3 次出提示与「重置密码」按钮（静态页，
重置=联系管理员在会话中一句话重置 .decide_pwd 后重建部署）。

11-20 改版（周老师 00:31 三点意见落地）：
① 决策本体 UI 对齐侧栏「标讯候选决策」组件（refresh_board_widgets.py 同源）：桌面表格交互
   编号|招标单位/项目|预算|投标截止|业务标签|投标建议|决策（chips），不再用手机卡片式；
② 修复 30 分钟免密失效真 bug：原实现 dek 存 base64、恢复时按 hex 解析（ab 函数），
   必然解密失败→每次都要输密码。改为存 hex（hexE），与 ab 解析一致；
11-27 修复免密跨部署失效真 bug（周老师 09:10 报告：半小时内再次登录仍要输密码）：
   原实现每次构建 os.urandom 随机 DEK，重部署后旧免密钥匙解密新数据包必然失败。
   DEK 改为确定性派生 PBKDF2(密码, b'decide-dek-v1'+工作级盐 .decide_salt)，
   跨构建/重部署恒定，免密 30 分钟真正跨部署生效；blob 升 v2（废弃 wct/wiv 包裹层）。
③ 窄屏（手机）表格横向滚动，交互与桌面一致。"""
import json, datetime, base64, sys
from pathlib import Path

# 2026-11-20 与侧栏「标讯晨报·决策一体」组件同源：数据/列序/交互状态机全部收敛到
# decision_core.py（契约见其文件头）；本文件只做网页适配（localStorage 草稿+指令生成+加密门禁）。
import decision_core

BIDDING = Path("/Users/zhouhq/Documents/kimi/workspace/bidding-daily")
OUT = BIDDING / "decide.html"
SEAL = BIDDING / "gate" / "seal.gif"   # 11-19 个人签章（与厂商看板同源 seal.gif 的本地副本）

PWD_FILE = BIDDING / ".decide_pwd"
SALT_FILE = BIDDING / ".decide_salt"   # 11-27 确定性 DEK 派生盐（工作区级、持久；免密跨部署生效的前提）

def load_pwd():
    if PWD_FILE.exists():
        return PWD_FILE.read_text().strip()
    return ""

def load_salt() -> bytes:
    """稳定工作级盐：已存则复用，缺失则生成并落盘（chmod 600）。DEK=PBKDF2(密码, b'decide-dek-v1'+salt)，
    故同一密码+同一盐 → 每次构建/重部署 DEK 恒定，免密钥匙（localStorage DEK hex）跨部署持续有效。"""
    import os
    if SALT_FILE.exists():
        return bytes.fromhex(SALT_FILE.read_text().strip())
    salt = os.urandom(16)
    SALT_FILE.write_text(salt.hex(), encoding="utf-8")
    try:
        SALT_FILE.chmod(0o600)
    except Exception:
        pass
    return salt

APP_CSS = r'''
  /* ===== 决策应用本体（11-20 对齐侧栏组件表格交互） ===== */
  #app { display:none; padding:16px; max-width:1120px; margin:0 auto; }
  .head { display:flex; justify-content:space-between; align-items:baseline; margin:4px 2px 12px; flex-wrap:wrap; gap:4px; }
  h1.a { font-size:18px; }
  .meta { font-size:12px; color:#888; }
  .meta2 { font-size:11.5px; color:#a0a8b5; margin:-6px 2px 10px; }
  /* 与晨报组件同款 KPI 条（卡片样式本地适配，数字口径同源） */
  .kpi-strip { display:grid; grid-template-columns:repeat(4,1fr); gap:8px; margin:0 2px 10px; }
  .kpi { background:#fff; border:1px solid #eceff3; border-radius:10px; padding:10px 6px; text-align:center; }
  .kpi b { display:block; font-size:19px; font-weight:700; color:#1b2433; font-variant-numeric:tabular-nums; }
  .kpi span { font-size:11px; color:#8a94a6; }
  .kpi.ok b { color:#2e9e5b; }
  .kpi.warn b { color:#d5883f; }
  @media (max-width:640px){ .kpi-strip{grid-template-columns:repeat(2,1fr)} }
  .tip { font-size:12px; color:#999; margin:0 2px 12px; line-height:1.7; }
  /* 2026-12-04 "垂直滚动左冻结列不同步"根治：overflow-x:auto 会使 overflow-y 计算值为 auto，
     .tbl-wrap 成为游离滚动容器，Chrome 把 sticky 单元格丢进异步合成层，文档滚动时冻结列
     逐帧滞后（周老师桌面端实证截屏）。改为"容器内滚动"标准模式：wrap 限高+overflow:auto，
     竖向滚动发生在 wrap 内，sticky 相对 wrap 解析，合成层与内容同层移动，杜绝滞后。 */
  .tbl-wrap { overflow:auto; -webkit-overflow-scrolling:touch; max-height:calc(100dvh - 215px); min-height:240px; }
  @media (max-width:640px){ .tbl-wrap { max-height:calc(100dvh - 250px); } }
  /* 2026-11-27 手机端三修：表格设最小总宽防挤压；前两列冻结（横滑不丢项目）；表头吸顶 */
  table.dl { width:100%; min-width:880px; border-collapse:separate; border-spacing:0; font-size:13px; background:#fff; }
  table.dl th, table.dl td { text-align:left; padding:8px 10px; border-bottom:1px solid #eceff3; vertical-align:top; }
  table.dl th { font-size:11.5px; color:#8a94a6; font-weight:500; white-space:nowrap; background:#fafbfc; position:sticky; top:0; z-index:4; }
  table.dl th:nth-child(1), table.dl td:nth-child(1) { position:sticky; left:0; z-index:3; }
  table.dl th:nth-child(2), table.dl td:nth-child(2) { position:sticky; left:44px; z-index:3; box-shadow:5px 0 6px -5px rgba(27,36,51,.18); }
  table.dl th:nth-child(1), table.dl th:nth-child(2) { z-index:5; }
  table.dl td:nth-child(1), table.dl td:nth-child(2) { background:#fff; }
  table.dl th:nth-child(1) { width:44px; min-width:44px; }
  table.dl td:nth-child(2), table.dl th:nth-child(2) { min-width:200px; max-width:240px; }
  table.dl th:nth-child(3), table.dl th:nth-child(4) { min-width:86px; }
  table.dl td.num { color:#8a94a6; text-align:center; white-space:nowrap; font-variant-numeric:tabular-nums; }
  table.dl td.kv { white-space:nowrap; font-variant-numeric:tabular-nums; }
  .co { font-weight:600; font-size:13px; }
  .pj { font-size:12px; color:#666; margin-top:3px; line-height:1.5; }
  .tag-slot { width:100%; box-sizing:border-box; padding:5px 4px; font-size:12px; border:1px solid #dfe5ee; border-radius:6px; background:#fbfcfe; color:#1b2433; outline:none; font-family:inherit; margin-bottom:3px; white-space:nowrap; }
  .tag-slot:last-child { margin-bottom:0; }
  .tag-slot:focus { border-color:#0b5cad; background:#fff; }
  .rec-sel { width:100%; box-sizing:border-box; padding:6px 8px; font-size:12.5px; border:1px solid #dfe5ee; border-radius:7px; background:#fbfcfe; color:#1b2433; outline:none; font-family:inherit; min-width:90px; }
  .rec-sel:focus { border-color:#0b5cad; background:#fff; }
  .rec-seg { display:flex; gap:6px; }
  .chip { flex:1; padding:6px 0; font-size:12.5px; border-radius:7px; border:1px solid #dfe5ee; background:#fafafa; color:#666; cursor:pointer; white-space:nowrap; font-family:inherit; min-width:56px; }
  .chip.pos[aria-pressed="true"] { background:#2f6fed; color:#fff; border-color:#2f6fed; }
  .chip.neg[aria-pressed="true"] { background:#d5483f; color:#fff; border-color:#d5483f; }
  .empty { text-align:center; color:#888; padding:40px 0; font-size:14px; }
  /* 2026-12-04 配合容器内滚动：foot 不再 sticky（原来 sticky bottom 在 wrap 成滚动容器后
     参照系错乱，按钮曾悬浮在表格中部遮挡行）；改为静态置于 wrap 之下，随页面常显 */
  .foot { background:#f6f7f9; padding:10px 0 16px; }
  .gen { width:100%; padding:14px 0; font-size:16px; font-weight:600; border:none; border-radius:10px; background:#2f6fed; color:#fff; cursor:pointer; }
  .gen:disabled { opacity:.5; }
  .copybtn { width:100%; margin-top:8px; padding:10px 0; font-size:14px; font-weight:600; border:1px solid #2f6fed; border-radius:10px; background:#fff; color:#2f6fed; cursor:pointer; }
  .stat { text-align:center; font-size:12px; color:#888; margin-top:8px; }
  .msg { font-size:13px; margin-top:8px; line-height:1.6; }
  .msg.ok { color:#2e9e5b; } .msg.err { color:#d5483f; }
  textarea { width:100%; height:90px; margin-top:10px; padding:8px; font-size:13px; border:1px solid #ddd; border-radius:8px; box-sizing:border-box; }
'''

APP_HTML = r'''
<div class="head"><h1 class="a">标讯候选决策</h1><span class="meta" id="batch"></span></div>
<!-- 2026-11-21 与「标讯晨报」侧栏看板同口径状态条：数字一律由 build 时从台账/晨报元数据动态取，杜绝两份 UI 各自演进 -->
<div class="kpi-strip" id="kpiStrip">
  <div class="kpi"><b id="kpiProposed">–</b><span>初选候选</span></div>
  <div class="kpi ok"><b id="kpiAdopted">–</b><span>已采纳上板</span></div>
  <div class="kpi warn"><b id="kpiPending">–</b><span>待决策</span></div>
  <div class="kpi"><b id="kpiBoard">–</b><span>看板项目</span></div>
</div>
<div class="meta2" id="boardMeta"></div>
<div class="tip">编号为台账全局递增编号（非本批序号），历史上已闭环的编号不再显示。点选「纳入 / 不纳入」（本机自动保存，刷新不丢）→ 底部生成决策指令 → 一键复制 → 粘贴到 Kimi「银信标讯」项目对话发送即执行。</div>
<div class="tbl-wrap"><table class="dl">__HEAD__<tbody id="body"></tbody></table></div>
<div class="empty" id="empty" style="display:none">本批次暂无待确认候选</div>
<div class="foot">
  <button class="gen" id="gen">生成决策指令并复制</button>
  <div class="stat" id="stat"></div>
  <div class="msg" id="msg"></div>
  <textarea id="out" readonly style="display:none"></textarea>
  <button class="copybtn" id="copybtn" style="display:none">📋 复制指令</button>
</div>
'''

APP_JS = r'''
function start(DATA){
  var appEl=document.getElementById('app'); if(appEl) appEl.style.display='block';
  var $=function(id){return document.getElementById(id)};
  $('batch').textContent=DATA.batch+' 批次 · '+DATA.items.length+' 条候选';
  (function(){ /* 与晨报同口径 KPI 状态条 */
    var L=DATA.loop; if(!L){document.getElementById('kpiStrip').style.display='none';return}
    var set=function(id,v){document.getElementById(id).textContent=(v==null?'–':v)};
    set('kpiProposed',L.proposed);set('kpiAdopted',L.adopted);set('kpiPending',L.pending);set('kpiBoard',L.board_total);
    var bm=document.getElementById('boardMeta');
    if(L.board_version){bm.textContent='看板 '+L.board_version+(L.board_total!=null?' · '+L.board_total+' 个项目':'')+(L.board_date?' · '+L.board_date+' 更新':'')}
    else{bm.style.display='none'}
  })();
  var KEY='decide-'+DATA.batch;
  var core=window.DecisionCore.create({
    data:DATA, body:'body',
    persist:function(d){ try{localStorage.setItem(KEY,JSON.stringify(d))}catch(e){} },
    onStat:function(n,t){ $('stat').textContent='已决 '+n+' / '+t+' 条（本机自动保存）' }
  });
  (function(){ try{ var v=localStorage.getItem(KEY); if(v){ core.restore(JSON.parse(v)); return } }catch(e){} core.reset(); })();
  if(!DATA.items.length){
    document.querySelector('.tbl-wrap').style.display='none';
    $('empty').style.display='block';
    $('gen').disabled=true;
    $('stat').textContent='本批次无需决策';
  }
  $('gen').addEventListener('click',function(){
    var r=core.collect();
    if(r.errors.length){ $('msg').className='msg err'; $('msg').innerHTML=r.errors.join('<br/>'); return }
    if(!r.list.length){ $('msg').className='msg err'; $('msg').textContent='请先点选至少一条'; return }
    var byNo={}; DATA.items.forEach(function(it){ byNo[it.push_no]=it });
    var parts=r.list.map(function(d){
      var it=byNo[d.push_no];
      var s=d.push_no+(d.decision==='纳入'?'纳入':'不纳入');
      var ts=String(d.tags||'').split(',').filter(Boolean);
      var orig=String(it.tags||'').split(/[,，、;；\s]+/).map(function(t){return t.trim()}).filter(Boolean);
      if(ts.join()!==orig.join())s+='（标签：'+ts.join('、')+'）';
      if(d.rec!==it.rec)s+='（建议：'+d.rec+'）';
      return s;
    });
    var txt='【候选决策 '+DATA.batch+'】'+parts.join('；');
    $('out').style.display='block';$('out').value=txt;$('copybtn').style.display='block';
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(txt).then(function(){
        $('msg').className='msg ok';$('msg').textContent='已复制 '+parts.length+' 条决策指令，请到 Kimi「银信标讯」项目对话粘贴发送';
      },function(){$('msg').className='msg ok';$('msg').textContent='复制失败，请长按上方文本框手动复制'});
    }else{$('msg').className='msg ok';$('msg').textContent='请长按上方文本框手动复制后发送到 Kimi 对话'}
  });
  $('copybtn').addEventListener('click',function(){
    var txt=$('out').value;
    if(!txt){$('msg').className='msg err';$('msg').textContent='请先生成决策指令';return}
    function okMsg(m){$('msg').className='msg ok';$('msg').textContent=m}
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(txt).then(function(){okMsg('已复制，请到 Kimi「银信标讯」项目对话粘贴发送')},function(){
        $('out').select();document.execCommand&&document.execCommand('copy');okMsg('已复制（兼容模式），请到 Kimi 对话粘贴发送');
      });
    }else{$('out').select();document.execCommand&&document.execCommand('copy');okMsg('已复制（兼容模式），请到 Kimi 对话粘贴发送')}
  });
}
'''

GATE_JS = r'''
(function(){
  var BLOB=JSON.parse(document.getElementById('blob').textContent);
  /* ===== 11-19 登录门禁（厂商看板同款作业；11-20 修复免密：dek 统一 hex 编解码） ===== */
  var SEAL_URI = /*__SEAL__*/'';
  var GRACE_KEY = 'decide_gate_grace_v1', GRACE_MS = 30 * 60 * 1000;   // 同一设备 30 分钟免密会话
  var NAME_KEY = 'decide_gate_name_v1';
  var ALIAS = {'周红青':'周老师'};          // 姓名别名（与厂商看板口径一致）
  var ALLOWED = ['周老师'];
  /* 11-27 blob v2：DEK=PBKDF2(密码, SHA-256('decide-dek-v1'‖salt)) 确定性派生（与构建端同式），
     免密钥匙（GRACE_KEY 存 DEK hex）跨部署持续有效。 */
  var __fails = 0, __busy = false;
  function esc(x){return String(x==null?'':x).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
  function ab(h){var a=new Uint8Array(h.length/2);for(var i=0;i<a.length;i++)a[i]=parseInt(h.substr(i*2,2),16);return a;}
  function hexE(buf){var u8=new Uint8Array(buf),s='';for(var i=0;i<u8.length;i++){s+=('0'+u8[i].toString(16)).slice(-2);}return s;}
  function dekSaltBuf(){
    var pre=new TextEncoder().encode('decide-dek-v1'), s=ab(BLOB.salt);   // 与构建端 b'decide-dek-v1'+原始盐字节 同式
    var buf=new Uint8Array(pre.length+s.length); buf.set(pre); buf.set(s,pre.length);
    return buf;
  }
  function pbkdf2(pwd,saltBuf,iter){
    var enc=new TextEncoder();
    return crypto.subtle.importKey('raw',enc.encode(pwd),'PBKDF2',false,['deriveKey']).then(function(k){
      return crypto.subtle.deriveKey({name:'PBKDF2',salt:saltBuf,iterations:iter,hash:'SHA-256'},k,{name:'AES-GCM',length:256},true,['decrypt']);
    });
  }
  function gateShow(html){var g=document.getElementById('gate');g.innerHTML=html;g.classList.remove('hide');g.style.display='flex';}
  function gateHide(){var g=document.getElementById('gate');g.classList.add('hide');setTimeout(function(){g.style.display='none'},250);}
  function decryptWithKey(key){
    return crypto.subtle.decrypt({name:'AES-GCM',iv:ab(BLOB.iv)},key,ab(BLOB.ct))
      .then(function(pt){return JSON.parse(new TextDecoder().decode(pt));});
  }
  /* 30 分钟免密：本机会话记忆（DEK+时间戳，过期/解密失败即回落密码常态） */
  function gateBoot(){
    try{
      var g=JSON.parse(localStorage.getItem(GRACE_KEY)||'null');
      if(g&&g.dek&&(Date.now()-g.t)<GRACE_MS){
        crypto.subtle.importKey('raw',ab(g.dek),'AES-GCM',false,['decrypt']).then(function(key){
          return decryptWithKey(key);
        }).then(function(DATA){gateHide();start(DATA);}).catch(function(){
          localStorage.removeItem(GRACE_KEY);gateLock();
        });
        return;
      }
      localStorage.removeItem(GRACE_KEY);
    }catch(e){}
    gateLock();
  }
  function gateLock(){
    var lastName='';
    try{lastName=localStorage.getItem(NAME_KEY)||'';}catch(e){}
    gateShow('<div class="gate-card" id="gCard">'
      +(SEAL_URI?'<img class="gseal" src="'+SEAL_URI+'" alt="" aria-hidden="true">':'')
      +'<div class="gico">🔐</div>'
      +'<h2>标讯候选决策</h2>'
      +'<div class="gsub">授权访问 · 银信标讯看板</div>'
      +'<div class="gfield"><label>姓名</label><input id="gName" type="text" placeholder="请输入姓名" autocomplete="username" value="'+esc(lastName)+'"></div>'
      +'<div class="gfield" style="position:relative"><label>访问密码</label><input id="gPwd" type="password" placeholder="请输入访问密码" autocomplete="current-password" style="padding-right:42px">'
      +'<span id="gPwdEye" role="button" tabindex="0" aria-label="显示密码" title="显示密码" style="position:absolute;right:2px;bottom:0;cursor:pointer;user-select:none;width:36px;height:36px;display:inline-flex;align-items:center;justify-content:center;border-radius:8px;color:#8a94a3">'
      +'<svg id="gEyeOpen" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="display:block"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/></svg>'
      +'<svg id="gEyeShut" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="display:none"><path d="M2 12s3.5-7 10-7c2.2 0 4.1.8 5.7 2M22 12s-3.5 7-10 7c-2.2 0-4.1-.8-5.7-2"/><path d="M3 3l18 18"/></svg></span></div>'
      +'<button type="button" id="gLogin" class="gbtn">登 录</button>'
      +'<div class="gerr" id="gErr"></div>'
      +'<div id="gExtra"></div>'
      +'<div class="gprog" id="gProg" style="display:none"><span class="spinner"></span>验证中…</div>'
      +'</div>');
    var nameEl=document.getElementById('gName'),pwdEl=document.getElementById('gPwd');
    var go=function(){
      if(__busy)return;
      if(!nameEl.value.trim()){nameEl.focus();return;}
      if(!pwdEl.value){pwdEl.focus();return;}
      tryUnlock(nameEl.value.trim(),pwdEl.value);
    };
    [nameEl,pwdEl].forEach(function(el){el.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();go();}});});
    document.getElementById('gLogin').addEventListener('click',go);
    [nameEl,pwdEl].forEach(function(el){el.addEventListener('input',function(){
      var e2=document.getElementById('gErr');if(e2)e2.textContent='';
    });});
    pwdEl.focus();
  }
  function failUnlock(msg){
    __fails++;__busy=false;
    document.getElementById('gProg').style.display='none';
    document.getElementById('gName').disabled=false;
    var pe=document.getElementById('gPwd');pe.disabled=false;
    document.getElementById('gErr').textContent=msg;
    var card=document.getElementById('gCard');card.classList.remove('shake');void card.offsetWidth;card.classList.add('shake');
    if(__fails>=3){
      document.getElementById('gExtra').innerHTML='<div class="ghint">已连续输错 '+__fails
        +' 次，请核对姓名与密码（注意大小写）。<br/>如遗忘密码，点下方「重置密码」。</div>'
        +'<button type="button" class="greset" id="gReset">重置密码</button>';
      document.getElementById('gReset').addEventListener('click',function(){
        document.getElementById('gExtra').innerHTML='<div class="ghint">密码重置请联系看板管理员（在 Kimi 会话中说一句话即可重置）；重置后重新打开本页，使用新密码登录。</div>';
      });
    }
    pe.focus();pe.setSelectionRange(pe.value.length,pe.value.length);
  }
  // 2026-12-02 周老师钦定通用规则：密码可见性切换（事件委托防重绘冲掉；SVG 双图标；键盘可达）
function __togglePwdEye(){
  var pe=document.getElementById('gPwd'),eye=document.getElementById('gPwdEye');
  if(!pe||!eye)return;
  var show=pe.type==='password';
  pe.type=show?'text':'password';
  var o=document.getElementById('gEyeOpen'),c=document.getElementById('gEyeShut');
  if(o)o.style.display=show?'none':'block';
  if(c)c.style.display=show?'block':'none';
  eye.title=show?'隐藏密码':'显示密码';
  eye.setAttribute('aria-label',eye.title);
}
document.addEventListener('click',function(e){var t=e.target;if(t&&t.closest&&t.closest('#gPwdEye'))__togglePwdEye();});
document.addEventListener('keydown',function(e){if((e.key==='Enter'||e.key===' ')&&e.target&&e.target.id==='gPwdEye'){e.preventDefault();__togglePwdEye();}});
function tryUnlock(name,pwd){
    __busy=true;
    document.getElementById('gErr').textContent='';
    document.getElementById('gProg').style.display='';
    document.getElementById('gName').disabled=true;
    document.getElementById('gPwd').disabled=true;
    var realName=ALIAS[name]||name;
    if(ALLOWED.indexOf(realName)<0){failUnlock('姓名未授权');return;}
    pbkdf2(pwd,dekSaltBuf(),BLOB.iter).then(function(key){
      return crypto.subtle.exportKey('raw',key).then(function(raw){
        try{localStorage.setItem(NAME_KEY,name);}catch(e){}
        try{localStorage.setItem(GRACE_KEY,JSON.stringify({t:Date.now(),dek:hexE(raw)}));}catch(e){}  // 免密会话起算（hex，与 ab 解析一致）
        return decryptWithKey(key);
      });
    }).then(function(DATA){
      gateHide();start(DATA);
    }).catch(function(){
      failUnlock('姓名或密码不正确');
    });
  }
  document.addEventListener('DOMContentLoaded',gateBoot);
'''

GATE_CSS = r'''
  * { margin:0; padding:0; box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  body { font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; background:#f6f7f9; color:#1a1a1a; }
  /* ===== 11-19 登录门禁：抄金融IT厂商中标看板登录作业（周老师钦定模板） ===== */
  :root { --accent:#0b5cad; --ink:#1b2433; --ink2:#46536a; --ink3:#8a94a6; --line:#dfe5ee; }
  #gate { position:fixed; inset:0; z-index:100; background:radial-gradient(1200px 600px at 20% -10%,#16345e 0%,#0d1f3a 55%,#0a1830 100%); display:flex; align-items:center; justify-content:center; padding:20px; }
  #gate.hide { opacity:0; transition:opacity .25s; }
  .gate-card { position:relative; background:rgba(255,255,255,.97); border-radius:18px; box-shadow:0 24px 80px rgba(0,0,0,.45); width:400px; max-width:100%; padding:34px 30px 28px; text-align:center; }
  .gate-card .gseal { position:absolute; top:14px; right:14px; width:56px; transform:rotate(-8deg); opacity:.92; pointer-events:none; filter:drop-shadow(0 1px 3px rgba(160,30,30,.22)); }
  .gate-card .gico { width:56px; height:56px; margin:0 auto 16px; border-radius:16px; background:linear-gradient(135deg,#0b5cad,#123a6d); display:flex; align-items:center; justify-content:center; font-size:26px; }
  .gate-card h2 { font-size:17px; font-weight:700; }
  .gate-card .gsub { font-size:12px; color:var(--ink3); margin-top:6px; }
  .gate-card .gfield { margin-top:14px; text-align:left; }
  .gate-card .gfield label { display:block; font-size:11.5px; color:var(--ink3); margin-bottom:5px; letter-spacing:.05em; }
  .gate-card .gfield input { width:100%; box-sizing:border-box; padding:10px 12px; border:1px solid var(--line); border-radius:9px; font-size:14px; background:#fbfcfe; color:var(--ink); outline:none; transition:border-color .15s, box-shadow .15s; text-align:center; }
  .gate-card .gfield input:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(11,92,173,.12); background:#fff; }
  .gate-card .gfield input:disabled { opacity:.6; }
  .gate-card .gbtn { width:100%; margin-top:18px; padding:11px; border:none; border-radius:10px; background:var(--accent); color:#fff; font-size:14px; font-weight:700; cursor:pointer; }
  .gate-card .gbtn:disabled { opacity:.6; cursor:wait; }
  .gate-card .gerr { color:#c0392b; font-size:12px; margin-top:8px; min-height:16px; }
  .gate-card .ghint { margin-top:10px; font-size:12px; color:#8a6d1a; background:#fff8e6; border:1px solid #ecd9a0; border-radius:8px; padding:7px 10px; text-align:left; line-height:1.6; }
  .gate-card .greset { margin-top:8px; width:100%; padding:8px; border:1px solid var(--line); border-radius:9px; background:#fff; font-size:12.5px; color:var(--ink2); cursor:pointer; }
  .gate-card .greset:hover { border-color:var(--accent); color:var(--accent); }
  .gate-card .gprog { display:flex; align-items:center; justify-content:center; gap:7px; margin-top:14px; font-size:12.5px; color:var(--ink2); }
  .gate-card .gprog .spinner { width:14px; height:14px; border:2px solid var(--line); border-top-color:var(--accent); border-radius:50%; animation:gspin .7s linear infinite; }
  @keyframes gspin { to { transform:rotate(360deg); } }
  .shake { animation:shake .4s; }
  @keyframes shake { 0%,100% { transform:translateX(0); } 25% { transform:translateX(-7px); } 75% { transform:translateX(7px); } }
'''

GATE_HTML = r'''
<div id="gate"></div>
<div id="app">
__APP_HTML__
</div>
<script type="application/json" id="blob">__BLOB__</script>
<script>
__CORE_JS__
__GATE_JS__
__APP_JS__
})();
</script>
'''

OPEN_HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"/>
<meta name="mobile-web-app-capable" content="yes"/>
<link rel="manifest" href="/manifest.webmanifest"/>
<meta name="theme-color" content="#0a2540"/>
<meta name="robots" content="noindex,nofollow,noarchive"/>
<title>标讯候选决策 · 银信标讯看板</title>
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"/>
<meta http-equiv="Pragma" content="no-cache"/>
<meta http-equiv="Expires" content="0"/>
<style>__APP_CSS__</style>
</head>
<body>
__APP_HTML__
<script type="application/json" id="cand-data">__DATA__</script>
<script>
__CORE_JS__
(function(){
  var DATA=JSON.parse(document.getElementById('cand-data').textContent);
__APP_JS__
start(DATA);
})();
</script>
</body>
</html>'''

GATED_HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"/>
<meta name="mobile-web-app-capable" content="yes"/>
<link rel="manifest" href="/manifest.webmanifest"/>
<meta name="theme-color" content="#0a2540"/>
<meta name="robots" content="noindex,nofollow,noarchive"/>
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"/>
<meta http-equiv="Pragma" content="no-cache"/>
<meta http-equiv="Expires" content="0"/>
<title>标讯候选决策 · 银信标讯看板</title>
<style>__GATE_CSS____APP_CSS__</style>
</head>
<body>
<script>
/* ===== 2026-12-02 隔夜缓存自愈（周老师 09:03 报告：手机打开总显示上一天候选，需手动刷新）=====
根因：GitHub Pages/Fastly max-age=600 + 手机浏览器标签页复用渲染快照，隔夜打开不发起网络请求。
对策：页面内嵌构建令牌，打开即 no-store 拉一次当前页面比对令牌，不一致则整页换新（URL 加 ts 防回流）。
file:// 本地测试与带 ts 参数的页面跳过；失败静默（不影响使用）。 */
window.__DECIDE_BUILD__ = "__BUILD_TOKEN__";
(function(){
  try{
    if(location.protocol !== 'http:' && location.protocol !== 'https:') return;
    if(/[?&]ts=\d/.test(location.search)) return;
    fetch(location.pathname + '?ts=' + Date.now(), {cache:'no-store'})
      .then(function(r){ return r.text(); })
      .then(function(t){
        var m = t.match(/__DECIDE_BUILD__\s*=\s*"([^"]+)"/);
        if(m && m[1] && m[1] !== window.__DECIDE_BUILD__){
          location.replace(location.pathname + '?ts=' + Date.now());
        }
      }).catch(function(){});
  }catch(e){}
})();
</script>
__GATE_HTML__
</body>
</html>'''


def head_html():
    """共用列序契约 + 网页版列宽（列序以 decision_core.COLUMNS 为准，宽度和样式本地定）。"""
    widths = ["44px", None, "76px", "96px", "118px", "118px", "132px"]
    ths = []
    for c, w in zip(decision_core.COLUMNS, widths):
        ths.append(f'<th{f" style=\"width:{w}\"" if w else ""}>{c}</th>')
    return "<thead><tr>" + "".join(ths) + "</tr></thead>"


def main():
    data = decision_core.build_data()
    items = data["items"]
    batch = data["batch"]
    # 2026-11-21 与「标讯晨报」同口径状态条：数字从台账/晨报元数据动态取，禁手填
    try:
        pend_all = json.loads((BIDDING / "pending_candidates.json").read_text(encoding="utf-8"))
        proposed = len(pend_all)
        adopted = sum(1 for c in pend_all if c.get("status") == "纳入")
        pending_n = sum(1 for c in pend_all if str(c.get("status", "待确认")) in ("待确认", "None", ""))
    except Exception:
        proposed = adopted = pending_n = None
    meta = {}
    # 2026-11-23 事故固化：构建前先跑 meta 自愈（版本/总数/待决策数从 index.html+台账派生），
    # 杜绝 stale meta 污染本页 KPI；同步失败不阻塞构建（退回读取现有 meta）
    import subprocess
    try:
        subprocess.run([sys.executable, str(BIDDING / "tools" / "sync_loop_meta.py")],
                       check=False, capture_output=True, timeout=30)
    except Exception:
        pass
    mp = BIDDING / "reports" / "latest_meta.json"
    if mp.exists():
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    data["loop"] = {
        "proposed": proposed, "adopted": adopted, "pending": pending_n,
        "board_total": meta.get("total"), "board_version": meta.get("version"),
        "board_date": meta.get("date"),
    }
    app_html = APP_HTML.replace("__HEAD__", head_html())
    pwd = load_pwd()
    if pwd:
        import os, hashlib
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        ITER = 310000
        salt = load_salt()
        # 11-27 修复免密跨部署失效真 bug：DEK 原为每次构建随机（os.urandom），重部署即作废
        # localStorage 免密钥匙。改为 密码+固定盐 确定性派生，跨构建/重部署恒定；改密码即换 DEK。
        dek = hashlib.pbkdf2_hmac('sha256', pwd.encode(), b'decide-dek-v1' + salt, ITER, dklen=32)
        iv = os.urandom(12)
        ct = AESGCM(dek).encrypt(iv, json.dumps(data, ensure_ascii=False).encode(), None)
        blob = {"v": 2, "iter": ITER, "salt": salt.hex(), "iv": iv.hex(), "ct": ct.hex()}
        payload = json.dumps(blob, ensure_ascii=False)
        seal_uri = "data:image/gif;base64," + base64.b64encode(SEAL.read_bytes()).decode() if SEAL.exists() else ""
        import datetime as _dt
        build_token = f"{data.get('loop', {}).get('board_version') or ''}@{_dt.datetime.now().isoformat(timespec='seconds')}"
        page = (GATED_HTML.replace("__GATE_CSS__", GATE_CSS)
                          .replace("__APP_CSS__", APP_CSS)
                          .replace("__GATE_HTML__", GATE_HTML)
                          .replace("__APP_HTML__", app_html)
                          .replace("__GATE_JS__", GATE_JS)
                          .replace("__APP_JS__", APP_JS)
                          .replace("__CORE_JS__", decision_core.CORE_JS)
                          .replace("__BLOB__", payload)
                          .replace("__BUILD_TOKEN__", build_token)
                          .replace("/*__SEAL__*/''", "/*__SEAL__*/'" + seal_uri + "'"))
        OUT.write_text(page, encoding="utf-8")
        print(f"decide.html written (GATED): {len(items)} items, batch {batch}")
    else:
        page = (OPEN_HTML.replace("__APP_CSS__", APP_CSS)
                         .replace("__APP_HTML__", app_html)
                         .replace("__APP_JS__", APP_JS)
                         .replace("__CORE_JS__", decision_core.CORE_JS)
                         .replace("__DATA__", decision_core.data_json(data)))
        OUT.write_text(page, encoding="utf-8")
        print(f"decide.html written (OPEN): {len(items)} items, batch {batch} — 未设密码！写 .decide_pwd 后重建即为加密版")
    # 2026-11-23 事故固化：决策页与晨报 Widget 同源同刻刷新，杜绝侧栏停留凌晨快照
    try:
        import subprocess
        r = subprocess.run([sys.executable, str(BIDDING / "tools" / "refresh_morning_widget.py")],
                           check=False, capture_output=True, text=True, timeout=60)
        print(r.stdout.strip() or r.stderr.strip() or "(refresh_morning_widget 无输出)")
    except Exception as e:
        print(f"⚠️ 晨报 Widget 联动刷新失败（不阻塞）: {e}")


if __name__ == "__main__":
    main()
