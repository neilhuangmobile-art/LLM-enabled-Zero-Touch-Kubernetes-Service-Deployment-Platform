# 專題展前檢查（2026-12-01）：在展場要用的電腦上執行，逐項印出「通過／注意／失敗」與下一步。
# 用法（PowerShell，在專案根目錄）：powershell -ExecutionPolicy Bypass -File scripts\expo_check.ps1
# 只讀取狀態、不修改任何設定；.env 只檢查變數名稱，不印出內容。
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$results = @()
function Add-Result($name, $state, $detail, $next) {
    $script:results += [pscustomobject]@{項目 = $name; 結果 = $state; 說明 = $detail; 下一步 = $next}
}

# 1. 程式版本
$branch = (git rev-parse --abbrev-ref HEAD) 2>$null
$commit = (git log --oneline -1) 2>$null
$dirty = (git status --porcelain --untracked-files=no) 2>$null
git fetch origin 2>$null | Out-Null
$behind = (git rev-list --count "HEAD..origin/$branch") 2>$null
if ($behind -and [int]$behind -gt 0) { Add-Result '程式版本' '失敗' "$branch 落後遠端 $behind 筆（目前 $commit）" '執行 git pull，再重跑這支檢查' }
elseif ($dirty) { Add-Result '程式版本' '注意' "$commit，有未提交的修改" '確認這些修改是不是要留著' }
else { Add-Result '程式版本' '通過' "$branch / $commit" '' }

# 2. 顯示卡
$smi = (nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader) 2>$null
if ($smi) { Add-Result '顯示卡' '通過' $smi '' } else { Add-Result '顯示卡' '失敗' '找不到 nvidia-smi' '確認 NVIDIA 驅動有裝好' }

# 3. .env 必要設定（只看名稱）
# .env 有中文註解，一定要用 UTF-8 讀（PowerShell 5.1 預設 ANSI 會讀壞、把好幾行黏在一起）
$envText = if (Test-Path .env) { Get-Content .env -Encoding UTF8 } else { @() }
foreach ($k in 'GEMINI_API_KEYS', 'FLASK_SECRET_KEY', 'LLM_ENGINE', 'DEPLOY_PIPELINE') {
    if ($envText -match "^$k=.+") { Add-Result ".env $k" '通過' '有設定' '' } else { Add-Result ".env $k" '失敗' '沒有設定' "在 .env 加上 $k" }
}
if ($envText -match '^CUSTOMER_CLUSTER_MODE=1') { Add-Result '網站模式' '注意' '目前是客戶自帶叢集模式' '展場用本機模式：.env 改 CUSTOMER_CLUSTER_MODE=0 後重開網站' }
else { Add-Result '網站模式' '通過' '本機模式' '' }

# 4. Kubernetes
$nodes = (kubectl get nodes --no-headers --request-timeout=8s) 2>$null
if ($nodes -match ' Ready ') { Add-Result 'Kubernetes' '通過' ($nodes -split "`n")[0] '' } else { Add-Result 'Kubernetes' '失敗' '連不上叢集' '開啟 Docker Desktop，等左下角顯示 Kubernetes running' }

# 5. 服務
function Test-Url($u) { try { (Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 8).StatusCode } catch { 0 } }
foreach ($p in @(@{n = '部署模型 8771'; u = 'http://127.0.0.1:8771/health'}, @{n = '監控模型 8772'; u = 'http://127.0.0.1:8772/health'},
        @{n = '推理模型 8773'; u = 'http://127.0.0.1:8773/health'}, @{n = '模型伺服器 8765'; u = 'http://127.0.0.1:8765/health'}, @{n = '網站 5050'; u = 'http://127.0.0.1:5050/'})) {
    $c = Test-Url $p.u
    if ($c -eq 200) { Add-Result $p.n '通過' 'HTTP 200' '' } else { Add-Result $p.n '失敗' "沒有回應（$c）" '執行 scripts\start_services.ps1 -Restart' }
}
try {
    $h = Invoke-RestMethod http://127.0.0.1:8765/health -TimeoutSec 8
    if ($h.deploy_loaded -and $h.monitor_loaded) { Add-Result '模型載入' '通過' "engine=$($h.engine)" '' }
    else { Add-Result '模型載入' '失敗' "deploy=$($h.deploy_loaded) monitor=$($h.monitor_loaded)" '重跑 start_services.ps1 -Restart，看 llama-server 視窗有沒有錯誤' }
} catch {}

# 6. 處理速度：自己寫的 5 句口語需求，量從輸入到審查完成的時間
$py = @'
import sys, time, statistics, os
os.environ["CUSTOMER_CLUSTER_MODE"] = "0"
sys.path.insert(0, ".")
import web_demo as w
c = w.app.test_client()
with c.session_transaction() as s: s["username"] = "expo-check"
qs = ["幫我把 nginx 開起來，兩個就好", "我寫好的網站打包成 nginx:1.27 了，幫我放上去用 8080",
      "社團成發要放一個報名頁，大概兩百人會看", "幫我開一個 redis 給我的程式當快取", "部署一個 postgres 資料庫，資料要留著"]
ts, bad = [], 0
for q in qs:
    t = time.time(); r = c.post("/api/deploy/parse", json={"input": q}); ts.append(time.time() - t)
    if r.status_code != 200: bad += 1
print(f"RESULT median={statistics.median(ts):.1f} max={max(ts):.1f} errors={bad}")
'@
$out = ($py | python - 2>$null) | Select-String '^RESULT'
if ($out) {
    $m = [regex]::Match($out.ToString(), 'median=([\d.]+) max=([\d.]+) errors=(\d+)')
    $med = [double]$m.Groups[1].Value; $err = [int]$m.Groups[3].Value
    $state = if ($err -gt 0) { '失敗' } elseif ($med -gt 20) { '注意' } else { '通過' }
    Add-Result '部署解析速度' $state "中位數 $med 秒，最長 $($m.Groups[2].Value) 秒，錯誤 $err 筆" $(if ($state -ne '通過') { '把結果貼給 Claude 看' } else { '' })
} else { Add-Result '部署解析速度' '失敗' '測試程式沒有跑完' '把這個視窗的錯誤訊息貼給 Claude' }

# 7. 顯存與磁碟
$smi2 = (nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits) 2>$null
if ($smi2) { $u, $t = $smi2 -split ','; $pct = [math]::Round(100 * [double]$u / [double]$t)
    Add-Result '顯存使用' $(if ($pct -gt 92) { '注意' } else { '通過' }) "$u / $t MiB（$pct%）" $(if ($pct -gt 92) { '關掉其他吃顯卡的程式' } else { '' }) }
$free = [math]::Round((Get-PSDrive C).Free / 1GB)
Add-Result 'C 槽剩餘空間' $(if ($free -lt 15) { '注意' } else { '通過' }) "$free GB" $(if ($free -lt 15) { '清出空間，Docker 映像檔會用到' } else { '' })

$results | Format-Table -AutoSize -Wrap
$fail = ($results | Where-Object 結果 -eq '失敗').Count
Write-Host "`n失敗 $fail 項，注意 $(($results | Where-Object 結果 -eq '注意').Count) 項。把整個表格貼給 Claude。"
