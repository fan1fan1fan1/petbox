$sourceRoot = "$env:USERPROFILE\.petdex\pets"
$targetRoot = "D:\22820\Desktop\code\10.program\10.pet\src\pet"
if(-not (Test-Path $sourceRoot)){
    Write-Host "源目录不存在" -ForegroundColor Red
    pause
    exit
}
New-Item -Path $targetRoot -ItemType Directory -Force | Out-Null
Get-ChildItem $sourceRoot -Directory | ForEach-Object {
    $dstPet = Join-Path $targetRoot $_.Name
    Write-Host "剪切 $($_.Name)"
    Move-Item $_.FullName $dstPet -Force
}
Write-Host "全部迁移完毕" -ForegroundColor Green
pause
