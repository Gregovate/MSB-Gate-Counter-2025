# Windows PowerShell 5.1+. Network mode collects the season folder recursively, including TrafficJournal.
# With a card reader, -CardRoot E:\ also copies the full SD directory tree.
[CmdletBinding()]
param([string]$GateUrl = 'http://192.168.3.30', [string]$CardRoot, [switch]$WholeCard,
      [string]$VerifyCollection, [string]$Destination = (Join-Path $env:LOCALAPPDATA 'MSB-Recovery'))
$ErrorActionPreference = 'Stop'
# Inspect a previous network collection locally, even when the final status request failed.
if ($VerifyCollection) {
    $prior = (Resolve-Path -LiteralPath $VerifyCollection).Path
    $status = Get-Content -LiteralPath (Join-Path $prior 'status-before.json') -Raw | ConvertFrom-Json
    $season = [string]$status.seasonFolder
    if ($status.device -ne 'espGateCounter' -or $season -notmatch '^/GC/[0-9]{4}$') {
        throw 'Unexpected Gate identity or season folder in saved status.'
    }
    $rows = @(Import-Csv -LiteralPath (Join-Path $prior 'manifest.csv') |
        Where-Object { $_.Path -eq $season -or $_.Path.StartsWith("$season/") })
    if (-not $rows.Count) { throw "No manifest entries for $season in $prior" }
    $verified = 0
    $issues = 0
    $exitLog = "$season/ExitLog.csv"
    $exitVerified = $false
    foreach ($row in $rows) {
        try {
            if ($row.Result -ne 'Size verified against listing') { throw $row.Result }
            $local = Join-Path (Join-Path $prior 'SD') $row.Path.TrimStart('/')
            if ((Get-Item -LiteralPath $local).Length -ne [long]$row.Bytes) { throw 'Size mismatch' }
            if ((Get-FileHash -LiteralPath $local).Hash -ne $row.SHA256) { throw 'Hash mismatch' }
            $verified++
            if ($row.Path -eq $exitLog) {
                $exitVerified = $true
                Write-Host "Verified exit log: $local"
            }
        } catch {
            $issues++
            Write-Warning "$($row.Path) - $($_.Exception.Message)"
        }
    }
    if (-not $exitVerified) { Write-Warning "No verified copy of $exitLog" }
    Write-Host "$season - $verified verified files, $issues manifest errors."
    if ($issues -or -not $exitVerified) { exit 1 }
    return
}
$folder = Join-Path $Destination ('GateEvidence-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
if ($CardRoot) {
    $source = (Resolve-Path -LiteralPath $CardRoot).Path
    $prefix = $source.TrimEnd('\') + '\'
    if (-not (Test-Path -LiteralPath (Join-Path $source 'GC') -PathType Container)) {
        throw 'Select the Gate SD card root containing GC.'
    }
    if ([IO.Path]::GetFullPath($folder).StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) {
        throw 'Choose a destination outside the SD card.'
    }
}
[IO.Directory]::CreateDirectory($Destination) | Out-Null
New-Item -ItemType Directory -Path $folder | Out-Null
Write-Host "Saving to $folder"
$manifest = Join-Path $folder 'manifest.csv'
$failures = 0
function Record-File($relative, $bytes, $hash, $result) {
    [pscustomobject]@{Path=$relative; Bytes=$bytes; SHA256=$hash; Result=$result} |
        Export-Csv -LiteralPath $manifest -NoTypeInformation -Append
}
if ($CardRoot) {
    # Exclude Windows volume metadata before descending into protected folders.
    $items = Get-ChildItem -LiteralPath $source -Force |
        Where-Object { $_.Name -notin 'System Volume Information','$RECYCLE.BIN' } |
        ForEach-Object {
            if ($_.PSIsContainer) { Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Force }
            else { $_ }
        }
    foreach ($item in $items) {
        $relative = $item.FullName.Substring($prefix.Length)
        $target = Join-Path (Join-Path $folder 'SD') $relative
        try {
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
            [IO.File]::Copy($item.FullName,$target)
            $hash = (Get-FileHash -LiteralPath $target).Hash
            if ($hash -ne (Get-FileHash -LiteralPath $item.FullName).Hash) { throw 'Card and copy hashes differ.' }
            Record-File $relative $item.Length $hash 'Verified against card'
        } catch { $failures++; Record-File $relative $item.Length '' $_.Exception.Message }
    }
} else {
    $base = $GateUrl.TrimEnd('/')
    function Get-GateText($route) {
        (Invoke-WebRequest -UseBasicParsing -Uri ($base + $route) -TimeoutSec 20).Content
    }
    $status = Get-GateText '/storageStatus'
    $info = $status | ConvertFrom-Json
    if ($info.device -ne 'espGateCounter' -or $info.seasonFolder -notmatch '^/GC/[0-9]{4}$') {
        throw "Unexpected Gate identity or season folder. Output: $folder"
    }
    $status | Set-Content -LiteralPath (Join-Path $folder 'status-before.json') -Encoding UTF8
    $season = $info.seasonFolder
    $root = if ($WholeCard) { '/' } else { $season }
    $pending = New-Object 'System.Collections.Generic.Queue[string]'
    $pending.Enqueue($root)
    try {
        while ($pending.Count -gt 0) {
            $dir = $pending.Dequeue()
            $data = Join-Path $folder 'SD'
            if ($dir -ne '/') { $data = Join-Path $data $dir.TrimStart('/') }
            Write-Host "Copying $dir"
            try {
                [IO.Directory]::CreateDirectory($data) | Out-Null
                $reply = Get-GateText ('/changeDirectory?dir=' + [uri]::EscapeDataString($dir))
                if ($reply.Trim() -ne "Changed directory to $dir") { throw "Could not select $dir" }
                $listing = Get-GateText '/listFiles'
                $lines = $listing -split '\r?\n'
                if ($lines[0] -ne "Files in ${dir}:" -or $lines[1] -ne "Name`tSize (bytes)`tLast Write") {
                    throw 'Unexpected listing header'
                }
            } catch {
                $failures++
                Record-File $dir '' '' $_.Exception.Message
                continue
            }
            foreach ($line in ($lines | Select-Object -Skip 2)) {
                if (-not $line.Trim()) { continue }
                $parts = $line -split "`t"
                $name = $parts[0].TrimEnd('/')
                $remote = $dir.TrimEnd('/') + '/' + $name
                try {
                    if ($parts.Count -ne 3 -or -not $name -or $name -in '.','..' -or
                        $name.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or $name.Contains('/')) {
                        throw 'Unrecognized listing entry'
                    }
                    if ($parts[1] -eq '(folder)') {
                        $pending.Enqueue($remote)
                        continue
                    }
                    if ($parts[1] -notmatch '^\d+$') { throw 'Missing file size' }
                    $target = Join-Path $data $name
                    $partial = Join-Path $folder 'transfer.partial'
                    Invoke-WebRequest -UseBasicParsing -Uri ($base + '/download?filename=' + [uri]::EscapeDataString($name)) -OutFile $partial -TimeoutSec 180
                    $length = (Get-Item -LiteralPath $partial).Length
                    if ($length -ne [long]$parts[1]) { throw 'Download length differs from listing' }
                    [IO.File]::Move($partial,$target)
                    Record-File $remote $length (Get-FileHash -LiteralPath $target).Hash 'Size verified against listing'
                } catch {
                    $failures++
                    Record-File $remote '' '' $_.Exception.Message
                }
            }
        }
    } finally {
        try {
            Get-GateText ('/changeDirectory?dir=' + [uri]::EscapeDataString($season)) | Out-Null
        } catch { Write-Warning "Could not return the file manager to $season. $($_.Exception.Message)" }
    }
    try {
        Get-GateText '/storageStatus' | Set-Content -LiteralPath (Join-Path $folder 'status-after.json') -Encoding UTF8
    } catch { Write-Warning "Could not collect final Gate status. $($_.Exception.Message)" }
}
if ($failures) { throw "$failures file(s) failed. See $manifest. Successful copies were kept." }
Write-Host "Collection finished: $folder"
