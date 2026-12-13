$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
Set-Location $env:USERPROFILE
$cli = Join-Path $env:USERPROFILE 'tools\arduino-cli\arduino-cli.exe'
$sketch = Join-Path $env:USERPROFILE 'CoCo-resume\esp32s3_resume'
$build = Join-Path $env:USERPROFILE 'CoCo-resume\build'
$log = Join-Path $env:USERPROFILE 'CoCo-resume\compile.txt'
$fqbn = 'esp32:esp32:esp32s3:CPUFreq=240,USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=custom'
& $cli compile --fqbn $fqbn --build-property 'compiler.cpp.extra_flags=-ffp-contract=off' --build-path $build --output-dir $build $sketch *> $log
$result = $LASTEXITCODE
Get-Content $log -Tail 35
exit $result
