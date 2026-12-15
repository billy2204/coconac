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
<h1>Tra cứu và trò chuyện</h1>
<nav><button id="new">Cuộc trò chuyện mới</button><small>CoCo Chat · 1,27 triệu tham số</small></nav>
<div id="hint">Mình tự tìm trong 7 tài liệu về ĐHQG-HCM, UIT và VIH. Hãy kiểm tra đoạn trích và nguồn. Mình có thể hiểu sai câu hỏi.</div><section id="log" aria-live="polite"></section>
<label><input id="only" type="checkbox"> Chỉ tra tài liệu</label><nav id="suggest"></nav>
<form><input aria-label="Tin nhắn" id="in" maxlength="80" autocomplete="off" required><button id="go">Gửi</button></form>
<footer>Giữ BOOT 3 giây rồi thả để trở về chế độ đo. Máy tự thoát sau 30 phút không dùng. Micro tạm dừng trong lúc chat.</footer>
</main>
<script>
const el=id=>document.getElementById(id), log=el('log');let session='';
function reset(){
 session=Array.from(crypto.getRandomValues(new Uint8Array(8)),x=>x.toString(16).padStart(2,'0')).join('');
 el('in').placeholder='Nhắn cho CoCo…';el('in').value='';
 el('suggest').textContent='';log.textContent='';
 for(const t of ['UIT thành lập năm nào?','Ai là hiệu trưởng UIT?','Hội trường VIH có bao nhiêu chỗ?','VIH-01','ĐHQG-HCM là gì?','Thành lập năm nào?']){
   let b=document.createElement('button');b.textContent=t;b.onclick=()=>{el('in').value=t;el('go').click()};el('suggest').append(b)
 }
}
function item(text,tag='p',style=''){
 const p=document.createElement(tag);p.className=style;p.textContent=text;log.append(p);log.scrollTop=log.scrollHeight;return p;
}
el('new').onclick=reset;reset();
document.querySelector('form').onsubmit=e=>{
 e.preventDefault();if(el('go').disabled)return;
 const prompt=el('in').value.trim();
 if(!prompt)return;
 const body=(el('only').checked?'K':'C')+session+':'+prompt;
 if(prompt.split(/\s+/).length>18||new TextEncoder().encode(prompt).length>160){
   item('Hãy hỏi ngắn hơn, tối đa 18 từ và 160 byte.','small');return
 }
 const x=new XMLHttpRequest();let cursor=0,done=false,source='';
 for(const b of document.querySelectorAll('button,input'))b.disabled=true;
 while(log.children.length>27)log.firstChild.remove();
 item(prompt,'p','me');el('in').value='';
 const answer=item(''), status=item('ESP32-S3 đang viết…','small');
 function read(){
   const text=x.responseText;
   while(true){
    const end=text.indexOf('\n',cursor);if(end<0)break;
    const line=text.slice(cursor,end);cursor=end+1;
    if(line[0]==='P')status.textContent='Đang đọc ngữ cảnh · '+line.slice(1)+' token';
    if(line[0]==='T'){status.textContent='Đang trả lời…';answer.textContent+=line.slice(1);}
    if(line[0]==='R')source=line.slice(1);
    if(line[0]==='D'){
      const [n,ms,first]=line.slice(1).split(' ').map(Number);
      status.textContent=source ? (source==='-'?'Tra cứu ngoại tuyến':'Nguồn · '+source.split(' ').slice(0,2).join(' ')+' · '+(source.endsWith('copy')?'Mô hình trích dẫn':'Trích trực tiếp'))+' · '+(ms/1000).toFixed(2)+' giây' : n+' token · '+(ms/1000).toFixed(2)+' giây · '+(1000*n/Math.max(ms,1)).toFixed(1)+' token/s · token đầu '+first+' ms';
      done=true;
    }
    log.scrollTop=log.scrollHeight;
   }
 }
 x.open('POST','/generate');x.timeout=65000;x.setRequestHeader('X-CoCo-LM','1');
 x.onprogress=read;x.onloadend=()=>{read();if(!done)status.textContent='Không nhận được câu trả lời. Kiểm tra chế độ chat hoặc rút ngắn câu hỏi.';
 for(const b of document.querySelectorAll('button,input'))b.disabled=false};
 x.send(body);
};
if(location.hash==='#kb'){el('in').value='Hội trường VIH có bao nhiêu chỗ?';el('go').click()}
if(location.hash==='#demo'){el('in').value='Bạn biết gì về Đại học Quốc gia HCM?';el('go').click()}
</script></body></html>)STORY";
