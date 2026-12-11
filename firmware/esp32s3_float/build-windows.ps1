param([switch]$Raw)
$ErrorActionPreference = 'Continue'
$cli = Join-Path $env:USERPROFILE 'tools\arduino-cli\arduino-cli.exe'
$sketch = Join-Path $env:USERPROFILE 'CoCo-float\esp32s3_float'
$mode = if($Raw){'raw'}else{'lossless'}
$build = Join-Path $env:USERPROFILE "CoCo-float\build-$mode"
$log = Join-Path $env:USERPROFILE "CoCo-float\compile-$mode.txt"
$flag = if($Raw){'-DCOCO_MODEL_RAW=1'}else{'-DCOCO_MODEL_RAW=0'}
$fqbn = 'esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=default'
& $cli compile --fqbn $fqbn --build-property "compiler.cpp.extra_flags=$flag" --build-path $build --output-dir $build $sketch *> $log
$result = $LASTEXITCODE
Get-Content $log -Tail 35
exit $result
