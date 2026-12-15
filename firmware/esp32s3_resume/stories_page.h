#pragma once
static const char kStoriesPage[]=R"STORY(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CoCo · Chat trên ESP32-S3</title>
<style>
*{box-sizing:border-box}body{background:#f5f5ef;color:#15352d;margin:0;font:16px/1.5 -apple-system,system-ui,sans-serif}
main{width:min(94%,680px);margin:4vh auto;padding:12px}header,form,nav{display:flex;align-items:center;gap:8px}header{justify-content:space-between}
b{font-size:24px;letter-spacing:-1px}small,footer{color:#506660;font-size:13px}h1{font:500 clamp(32px,6vw,46px)/1.1 Georgia,serif;margin:36px 0 12px;letter-spacing:-1px}
input,button{font:inherit;border-radius:16px;padding:13px 16px;border:1px solid #c4d1c9;background:white;color:inherit}
button{cursor:pointer}input{flex:1;min-width:0}input:focus{outline:2px solid #348368}
#go,button[aria-pressed=true]{background:#125641;color:white;border-color:#125641}button:disabled{opacity:.5}
nav{flex-wrap:wrap;margin:14px 0}nav button{padding:7px 12px;font-size:14px;background:transparent}
#log{max-height:43vh;min-height:20vh;overflow:auto;margin:12px 0;padding:8px 0;scrollbar-width:thin}
#log p{border-radius:18px;padding:14px 18px;background:white;width:fit-content;max-width:92%;margin:10px 0;overflow-wrap:anywhere;white-space:pre-wrap}
#log .me{margin-left:auto;background:#dbebdc}#log small{display:block;padding-left:8px}
footer{margin:18px 0}#hint{min-height:48px;font-size:15px;max-width:560px}
</style></head><body><main>
<header><b>CoCo</b><small>ESP32-S3 · Float32</small></header>
<h1>Trò chuyện trên chip</h1>
<nav><button id="vi" aria-pressed="true">Tiếng Việt</button><button id="en" aria-pressed="false">Truyện tiếng Anh</button></nav>
<div id="hint"></div><section id="log" aria-live="polite"></section>
<nav id="suggest"></nav>
<form><input aria-label="Tin nhắn" id="in" maxlength="80" autocomplete="off" required><button id="go">Gửi</button></form>
<footer>Giữ BOOT 3 giây rồi thả để trở về chế độ đo. Máy tự thoát sau 30 phút không dùng. Micro tạm dừng trong lúc chat.</footer>
</main>
<script>
const el=id=>document.getElementById(id), log=el('log');let vi=true;
function mode(flag){
 vi=flag;el('vi').setAttribute('aria-pressed',String(flag));el('en').setAttribute('aria-pressed',String(!flag));
 el('hint').textContent=flag?'CoCo-VI · 260.032 tham số. Hỏi ngắn về máy đo, cách gõ dừa hoặc chào hỏi. Mỗi câu độc lập, mô hình có thể trả lời sai.':'Stories260K · 260.032 tham số. Nhập câu mở đầu tiếng Anh để viết tiếp tối đa 60 token.';
 el('in').placeholder=flag?'Hỏi CoCo…':'Once upon a time';el('in').value='';
 el('suggest').textContent='';log.textContent='';
 for(const t of (flag?['Bạn là ai?','Bạn chạy ở đâu?','Gõ dừa mấy lần?']:['Once upon a time','A little cat','One sunny day'])){
   let b=document.createElement('button');b.textContent=t;b.onclick=()=>{el('in').value=t;el('go').click()};el('suggest').append(b)
 }
}
function item(text,tag='p',style=''){
 const p=document.createElement(tag);p.className=style;p.textContent=text;log.append(p);log.scrollTop=log.scrollHeight;return p;
}
el('vi').onclick=()=>mode(true);el('en').onclick=()=>mode(false);mode(true);
document.querySelector('form').onsubmit=e=>{
 e.preventDefault();if(el('go').disabled)return;
 const prompt=el('in').value.trim();
 if(!prompt)return;
 const body=vi?'V:'+prompt:prompt;
 if(vi?(prompt.split(/\s+/).length>18||new TextEncoder().encode(body).length>160):!/^[ -~]{1,64}$/.test(prompt)){
   item(vi?'Hãy hỏi ngắn hơn, tối đa 18 từ và 158 byte.':'Nhập 1–64 ký tự tiếng Anh không dấu.','small');return
 }
 const x=new XMLHttpRequest();let cursor=0,done=false;
 for(const b of document.querySelectorAll('button,input'))b.disabled=true;
 while(log.children.length>27)log.firstChild.remove();
 item(prompt,'p','me');el('in').value='';
 const answer=item(vi?'':prompt), status=item('ESP32-S3 đang viết…','small');
 function read(){
   const text=x.responseText;
   while(true){
    const end=text.indexOf('\n',cursor);if(end<0)break;
    const line=text.slice(cursor,end);cursor=end+1;
    if(line[0]==='T')answer.textContent+=line.slice(1);
    if(line[0]==='D'){
      const [n,ms,first]=line.slice(1).split(' ').map(Number);
      status.textContent=n+' token · '+(ms/1000).toFixed(2)+' giây · '+(1000*n/Math.max(ms,1)).toFixed(1)+' token/s · token đầu '+first+' ms';
      done=true;
    }
    log.scrollTop=log.scrollHeight;
   }
 }
 x.open('POST','/generate');x.timeout=35000;x.setRequestHeader('X-CoCo-LM','1');
 x.onprogress=read;x.onloadend=()=>{read();if(!done)status.textContent='Không nhận được câu trả lời. Kiểm tra chế độ chat hoặc rút ngắn câu hỏi.';
 for(const b of document.querySelectorAll('button,input'))b.disabled=false};
 x.send(body);
};
if(location.hash==='#demo'){el('in').value='Bạn đang chạy ở đâu?';el('go').click()}
</script></body></html>)STORY";
