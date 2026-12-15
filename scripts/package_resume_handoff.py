"""Single review Markdown + full tracked source/artifacts ZIP in Windows Downloads."""
from pathlib import Path
import hashlib,json,subprocess,zipfile
D=Path('/mnt/c/Users/Billy/Downloads');R=Path('reports/antigravity_resume');C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213')
head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip();files=subprocess.check_output(['git','ls-files'],text=True).splitlines();parts=[f'# CoCo — codebase, plan và trạng thái tiếp quản\n\nCommit `{head}`\nBranch `feature/s3-chat-20261215`\n\n', Path('reports/chat/REPORT.md').read_text(), '\n## Lịch sử bản cũ 1505\n\n', Path('reports/stories/REPORT.md').read_text(), '\n## Lịch sử firmware trước khi thêm chat\n\n', Path('reports/robust_s3/REPORT.md').read_text(), '\n## Lịch sử firmware trước khi sửa phiên gõ\n\n', Path('reports/ota/REPORT.md').read_text(), '\n## Lịch sử firmware hai lõi trước OTA\n\n', Path('reports/dual_core/REPORT.md').read_text(), '\n## Lịch sử bản một model trước khi chạy hai lõi\n\n', Path('reports/live_taps/REPORT.md').read_text().replace('**Firmware hiện tại**', '**Firmware Live cũ**'), '\n## Lịch sử bản trước khi có chế độ gõ trực tiếp\n\n', (R/'RESUME_STATUS.md').read_text(),'\n## Phạm vi tài liệu\n\nTài liệu dùng mã nguồn đã commit trên WSL. Phần web trong ZIP lấy từ bản sao trên WSL đã sửa App.tsx và bản build Windows. Git chỉ chứa bản vá web. ZIP chứa mã nguồn, firmware, nhật ký và bản Keras. Dữ liệu thô, môi trường và bản sao flash được lưu riêng.\nCác golden fixture C++ đã track từ trước vẫn giữ trong ZIP source. Các mảng weights/tables sinh tự động có trong\nZIP cùng hash; MD chứa generator và logic thay vì chép mảng số rất lớn.\n\n## Quy trình gốc trước khi có micro (tài liệu lịch sử)\n\n',(R/'PROTOCOL.md').read_text()]
code_ext={'.py','.h','.hpp','.cpp','.cc','.c','.ino','.ps1','.sh','.yaml','.yml','.toml','.ts','.tsx','.js','.jsx','.patch','.css','.html'};included=[];generated=[]
for name in files:
 p=Path(name)
 if not p.is_file() or (p.suffix not in code_ext and name not in ("scripts/chat_vi.txt","scripts/stories_vi.txt","docs/tinyllamas-LICENSE.txt")) or name.startswith(('data/','reports/')):continue
 if p.name in {'legacy_weights.h','assets.cpp','assets.h','model_data.cc','model_data.cpp','model_data.h','dsp_tables.h','test_vectors.h','verification_fixture.h','model_blob.cpp','model_blob.h','float_fixtures.h','full_test.h'} or ('artifacts/' in name and p.suffix in {'.h','.cc','.cpp'}):
  generated.append({'path':name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()});continue
 try:s=p.read_text()
 except UnicodeError:continue
 fence='````';
 while fence in s:fence+='`'
 parts.append('\n## File: '+name+'\n\n'+fence+'\n'+s+'\n'+fence+'\n');included.append(name)
for name in ['firmware/esp32s3_resume/README.md','firmware/esp32s3_resume/I2S_INPUT.md','reports/esp32s3_fullconfig/REPORT.md']:
 parts.extend(['\n## Tài liệu: '+name+'\n\n',Path(name).read_text(),'\n'])
parts.append('\n## Generated file manifest\n\n```json\n'+json.dumps(generated,indent=2)+'\n```\n')
md=D/'CoCo-Dialogue-20261215.md';md.write_text(''.join(parts));archive=D/'CoCo-Dialogue-20261215.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for name in files:
  p=Path(name)
  if p.is_file() and not name.startswith(('data/','.venv/')) and p.suffix!='.keras':z.write(p,'CoCo/'+name)
 for name in ('ap-visible.log','flash.log','verify-before.log','verify-final.log','rollback-boot.log','final-boot.log','restart.log','usb.log','dual.log','web-build.log','final-compile.log','pytest.log'):
  z.write(C.parent/'ota'/name,'ota-logs/'+name)
 for name in ('baseline.log','compile.log','pytest.log','first-boot.log','app0-verify.log','verify-before.log','dual.log','usb.log','final-state.log'):
  z.write(C.parent/'robust-s3'/name,'robust-logs/'+name)
 for name in ('vi-ready.log','vi-boot.log','vi-last.log','vi-ap.log','vi-transcript.log','app0-verify.log','compile-vi.log','all-tests.log'):
  z.write(C.parent/'s3-lm'/name,'chat-logs/'+name)
 for name in ('chat-boot.log','chat-ready.log','chat-test.log','chat-last.log','chat-ap.log','app1-verify.log','pytest-chat-final.log'):
  z.write(C.parent/'s3-lm15'/name,'dialogue-logs/'+name)
 web=C.parent/'ota'/'react'
 dist=Path('/mnt/c/Users/Billy/CoCo-resume/web-ota/dist')
 for root,prefix in [(web,'CoCo/web/'),(dist,'CoCo/web/dist/')]:
  for p in sorted(root.rglob('*')):
   rel=p.relative_to(root)
   if p.is_symlink() or not p.is_file() or set(rel.parts)&{'certs','node_modules','.git','.env'}:continue
   if p.suffix in {'.svg','.png','.ico','.webmanifest','.tsx','.ts','.js','.mjs','.css','.json','.html'}:
    z.write(p,prefix+rel.as_posix())
 for p in C.glob('*.log'):z.write(p,'raw-logs/'+p.name)
 for p in (C.parent/'live-taps').glob('*.log'):z.write(p,'live-logs/'+p.name)
 for p in (C.parent/'dual-core').glob('*.log'):z.write(p,'dual-logs/'+p.name)
 if (C/'final_model.keras').exists():z.write(C/'final_model.keras','external-checkpoint/final_model.keras')
 z.write(md,md.name)
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
bundle=D/'CoCo-Dialogue-20261215.bundle';subprocess.run(['git','bundle','create',str(bundle),'c1f6cb815aa72c8de5e7fb2e2fe0105880702c82..HEAD'],check=True)
manifest={'commit':head,'source_files_in_md':len(included),'generated_files_hashed':len(generated),'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in [md,archive,bundle]]};(D/'CoCo-Dialogue-20261215-files.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
