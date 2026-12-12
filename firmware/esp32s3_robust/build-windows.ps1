$ErrorActionPreference = 'Continue'
$cli = Join-Path $env:USERPROFILE 'tools\arduino-cli\arduino-cli.exe'
$sketch = Join-Path $env:USERPROFILE 'CoCo-robust\esp32s3_robust'
$build = Join-Path $env:USERPROFILE 'CoCo-robust\build'
$log = Join-Path $env:USERPROFILE 'CoCo-robust\compile.txt'
$fqbn = 'esp32:esp32:esp32s3:CPUFreq=240,USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=custom'
& $cli compile --fqbn $fqbn --build-property 'compiler.cpp.extra_flags=-ffp-contract=off' --build-path $build --output-dir $build $sketch *> $log
$result = $LASTEXITCODE
Get-Content $log -Tail 35
exit $result
