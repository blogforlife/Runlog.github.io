# 每日自动同步：拉佳明新训练 → 构建 → 提交推送 → 等 GitHub Pages 上线
#
# 用法： powershell -NoProfile -ExecutionPolicy Bypass -File scripts\daily-sync.ps1
#
# 退出码：0 正常（有新记录已发布 或 没有新记录）
#         2 佳明 token 失效       3 hugo 构建失败
#         4 git 提交/推送失败     5 推送后线上验证超时

# 外部命令（git/hugo）会往 stderr 写提示，用 Continue，失败与否一律看 $LASTEXITCODE
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try { $OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo

$Python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
$HugoCandidates = @(
  (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages\Hugo.Hugo.Extended_Microsoft.Winget.Source_8wekyb3d8bbwe'),
  (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links')
)
$SassDir = Join-Path $env:USERPROFILE 'tools\dart-sass'
$env:PATH = (($HugoCandidates + @($SassDir)) -join ';') + ';' + $env:PATH

function Write-Step($msg) { Write-Output "== $msg" }

# 1) 拉数据
Write-Step 'sync：从佳明拉取新训练'
$syncOut = & $Python (Join-Path $Repo 'scripts\sync_garmin.py') --limit 30 2>&1 | Out-String
$syncOut = $syncOut.Trim()
Write-Output $syncOut

if ($syncOut -match 'AUTH_FAILED') { Write-Output 'RESULT: AUTH_FAILED'; exit 2 }

$slugs = [regex]::Matches($syncOut, 'content[\\/]running[\\/]([0-9]{4}-[0-9]{2}-[0-9]{2}-[^\\/]+)[\\/]index\.md') |
  ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique

# 历史遗留：上一轮生成过但没提交的记录，也一并发布
$pending = @(git status --porcelain -uall -- content/running 2>$null |
  ForEach-Object { if ($_ -match 'content/running/([0-9]{4}-[0-9]{2}-[0-9]{2}-[^/]+)/index\.md') { $Matches[1] } } |
  Select-Object -Unique)
if ($pending.Count -gt 0) { $slugs = @($slugs) + @($pending) | Select-Object -Unique }

if (-not $slugs) {
  Write-Output 'RESULT: NO_NEW'
  exit 0
}

# 2) 构建
Write-Step 'build：hugo --gc --minify'
if (Test-Path (Join-Path $Repo 'public')) {
  Remove-Item (Join-Path $Repo 'public') -Recurse -Force -ErrorAction SilentlyContinue
}
$errFile = Join-Path $Repo '.hugo.err'
# 走 cmd，避免 PowerShell 把 hugo 的 stderr（WARN）当成 NativeCommandError 记录
if (Test-Path $errFile) { Remove-Item $errFile -Force -ErrorAction SilentlyContinue }
$proc = Start-Process -FilePath 'cmd.exe' `
  -ArgumentList '/c', ('hugo --gc --minify 2> "{0}"' -f $errFile) `
  -Wait -PassThru -NoNewWindow
$hugoExit = $proc.ExitCode
$errs = @()
if (Test-Path $errFile) { $errs = @(Get-Content $errFile -Encoding utf8 | Where-Object { $_ -match 'ERROR' }) }
if ($hugoExit -ne 0 -or $errs.Count -gt 0) {
  Write-Output ("hugo 退出码 $hugoExit；错误行：`n" + ($errs -join "`n"))
  Write-Output 'RESULT: BUILD_FAILED'
  exit 3
}

foreach ($s in $slugs) {
  $page = Join-Path $Repo ("public\run\$s\index.html")
  if (-not (Test-Path $page)) { Write-Output "构建产物缺失：$page"; Write-Output 'RESULT: BUILD_FAILED'; exit 3 }
}

# 3) 提交推送
Write-Step 'git：提交并推送'
$files = @($slugs | ForEach-Object { "content/running/$_/" })
$files += 'content/running/_index.md'
$changed = @(git status --porcelain -- @files | Where-Object { $_ })
if ($changed.Count -eq 0) { Write-Output 'RESULT: NO_NEW'; exit 0 }

git add -- $files 2>$null | Out-Null
$msg = '自动同步：' + (Get-Date -Format 'yyyy-MM-dd') + ' 训练记录'
git -c i18n.commitEncoding=utf-8 commit -q -m $msg 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Output 'RESULT: COMMIT_FAILED'; exit 4 }
git push 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Output 'RESULT: PUSH_FAILED'; exit 4 }

# 4) 等线上生效（Actions 构建 + 部署，通常 1~2 分钟）
Write-Step 'verify：等待线上页面'
$base = 'https://blogforlife.github.io/Runlog.github.io'
$deadline = (Get-Date).AddMinutes(6)
$okSlugs = @()
while ((Get-Date) -lt $deadline) {
  $okSlugs = @()
  foreach ($s in $slugs) {
    try {
      $r = Invoke-WebRequest -Uri "$base/run/$s/" -UseBasicParsing -TimeoutSec 20
      if ($r.StatusCode -eq 200) { $okSlugs += $s }
    } catch { }
  }
  if ($okSlugs.Count -eq $slugs.Count) { break }
  Start-Sleep -Seconds 10
}

Write-Output ("published: " + (($okSlugs | ForEach-Object { "$base/run/$_/" }) -join ' '))
if ($okSlugs.Count -eq $slugs.Count) { Write-Output 'RESULT: PUBLISHED'; exit 0 }
Write-Output 'RESULT: VERIFY_TIMEOUT'; exit 5
