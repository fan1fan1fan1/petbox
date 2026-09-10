$sourceRoot = "$env:USERPROFILE\.petdex\pets"
$targetRoot = "D:\22820\Desktop\code\10.program\10.pet\src\pet"
New-Item -Path $targetRoot -ItemType Directory -Force | Out-Null

$oldList = Get-ChildItem $sourceRoot -Directory

Write-Host "监控已启动，新宠物将直接剪切到项目目录，C盘不留副本"
Write-Host "Ctrl+C 停止`n"

while($true){
    Start-Sleep -Seconds 3
    $newList = Get-ChildItem $sourceRoot -Directory
    $diff = Compare-Object -ReferenceObject $oldList -DifferenceObject $newList -PassThru
    if($diff){
        foreach($petFolder in $diff){
            $dst = Join-Path $targetRoot $petFolder.Name
            Write-Host "检测新宠物：$($petFolder.Name) 正在剪切..." -ForegroundColor Yellow
            Move-Item -Path $petFolder.FullName -Destination $dst -Force
            Write-Host "$($petFolder.Name) 迁移完成，C盘已移除源文件`n" -ForegroundColor Green
        }
        $oldList = Get-ChildItem $sourceRoot -Directory
    }
}
