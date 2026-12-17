#pragma once
static const char kOtaPage[] = R"HTML(<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>CoCo · Cập nhật máy đo</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf3ec;color:#173929;font:16px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:510px;margin:0 auto;padding:36px 18px 60px}h1{margin:18px 0 8px;letter-spacing:-1px;font-size:29px;line-height:1.2}
header{display:flex;align-items:center;justify-content:space-between}b{letter-spacing:-1px;font-size:24px}
small{color:#456554;font-weight:600}section{background:white;padding:20px;border:1px solid #d7e4d8;border-radius:22px;margin:20px 0}
p{margin:8px 0 14px}label{display:block;font-weight:650}input{width:100%;margin:12px 0 18px;font:inherit;color:#345e4c}
button,input::file-selector-button{appearance:none;background:#14563b;border:0;border-radius:13px;color:white;font:inherit;font-weight:650;padding:14px;width:100%;cursor:pointer}
input::file-selector-button{width:auto;padding:11px;color:#13492e;background:#e3f2e8;margin-right:10px}
button:disabled{background:#dce7df;color:#56715e;cursor:default}progress{width:100%;accent-color:#1b7351;height:12px}
#message{margin:12px 0 0;overflow-wrap:anywhere}#message.error{color:#a33824}footer{color:#456151;font-size:14px}
</style></head><body><main>
<header><b>CoCo</b><small id="device">Đang kết nối…</small></header>
<h1>Cập nhật máy đo</h1>
<p id="current">Đang đọc phiên bản từ máy đo…</p>
<section><label for="file">Chọn tệp firmware (.bin)</label>
<input id="file" type="file" accept=".bin"><button id="send" disabled>Cập nhật</button>
<progress id="bar" value="0" max="100" hidden></progress>
<p role="status" aria-live="polite" id="message">Chọn tệp firmware ESP32-S3 (.bin).</p></section>
<footer>Giữ nguồn điện ổn định, mở trang này và duy trì kết nối Wi‑Fi của máy đo. Không cần Internet. Máy tự thoát nếu không sử dụng trong 10 phút.</footer>
</main><script>
(function(){
'use strict';
var el=function(id){return document.getElementById(id)}, f=el('file'),btn=el('send'),bar=el('bar'),msg=el('message');
var board=null,chosen=null,busy=false,revision=0;
function note(t,error){msg.className=error?'error':'';msg.textContent=t}
function read(){
 var x=new XMLHttpRequest();x.open('GET','/status');x.timeout=6000;
 x.onload=function(){try{
   if(x.status!==200)throw Error();
   board=JSON.parse(x.responseText);
   el('device').textContent=board.name;
   el('current').textContent='Bản đang chạy · '+(board.version||board.release)+' · '+board.slot;
   if(f.files.length)inspect();
 }catch(e){lost()}};
 function lost(){note('Không đọc được máy đo. Kiểm tra Wi‑Fi rồi tải lại trang.',true)}
 x.onerror=x.ontimeout=lost;x.send();
}
function inspect(){
 var file=f.files[0],n=++revision;chosen=null;btn.disabled=true;bar.hidden=true;
 if(!file||!board)return;
 if(file.size<65536||file.size>board.max+128){note('Kích thước tệp không hợp lệ.',true);return}
 var r=new FileReader();
 r.onerror=function(){note('Không đọc được tệp. Hãy tải về máy trước.',true)};
 r.onload=function(){
  if(n!==revision)return;
  var v=new DataView(r.result),tag='';
  for(var i=0;i<8;i++)tag+=String.fromCharCode(v.getUint8(i));
  if(board.unsigned){
   if(tag!=='COCOS3V1'&&v.getUint8(0)!==0xE9){note('Tệp không phải firmware ESP32 (.bin).',true);return}
   chosen=file;btn.disabled=false;btn.textContent='Nạp firmware ('+Math.ceil(file.size/1024)+' KB)';
   note('Sẵn sàng nạp trực tiếp (OTA mở, không kiểm tra chữ ký).');
   return;
  }
  var build=v.getUint32(8,true);
  if(tag!=='COCOS3V1'||v.getUint32(12,true)+128!==file.size){note('Cần đúng gói CoCo đã ký cho ESP32-S3.',true);return}
  if(build<=board.release){note('Bản này đã cài hoặc cũ hơn. Hãy chọn bản mới hơn.',true);return}
  chosen=file;btn.disabled=false;btn.textContent='Cập nhật lên '+build;
  note('Tệp '+Math.ceil(file.size/1024)+' KB. Máy đo sẽ kiểm tra chữ ký.');
 };r.readAsArrayBuffer(file.slice(0,128));
}
f.onchange=inspect;
btn.onclick=function(){
 if(busy||!chosen)return;
 busy=true;f.disabled=btn.disabled=true;bar.hidden=false;bar.value=0;
 var x=new XMLHttpRequest();x.open('POST','/update');x.timeout=150000;
 x.setRequestHeader('Content-Type','application/octet-stream');x.setRequestHeader('X-CoCo-Session',board.token);
 x.upload.onprogress=function(e){if(e.lengthComputable){bar.value=Math.floor(100*e.loaded/e.total);
 note(bar.value<100?'Đang gửi · '+bar.value+'%':'Đang xác minh và ghi firmware…')}};
 function fail(t){busy=false;btn.disabled=f.disabled=false;note(t,true)}
 x.onerror=x.ontimeout=function(){fail('Mất kết nối. Mở lại chế độ cập nhật và kiểm tra phiên bản trước khi thử lại.')};
 x.onload=function(){
  if(x.status!==200||x.responseText!=='STAGED'){fail(x.responseText||'Máy đo từ chối gói cập nhật.');return}
  bar.value=100;btn.textContent='Đã ghi gói';
  note('Máy đang khởi động lại và tự kiểm tra. Chờ khoảng 15 giây, kết nối lại Wi-Fi của máy đo nếu cần, rồi tải lại trang để xác nhận phiên bản.');
 };
 note('Đang gửi gói…');x.send(chosen);
};read();
})();
</script></body></html>)HTML";
