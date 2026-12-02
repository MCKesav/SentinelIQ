param([switch]$WithModel, [switch]$WithAuditPhoto)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Get-VerifiedAsset($Url, $Target, $Hash) {
    $parent = Split-Path -Parent $Target
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path -LiteralPath $Target) {
        if ((Get-FileHash -LiteralPath $Target).Hash -ne $Hash) {
            throw "Existing file differs from the recorded SHA-256. Review it before retrying: $Target"
        }
        return
    }
    $partial = "$Target.partial"
    curl.exe --fail --location --silent --show-error --max-time 180 --user-agent 'SentinelIQ prototype evaluation' --output $partial $Url
    if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $partial).Hash -ne $Hash) {
        throw "Download or SHA-256 verification failed: $partial"
    }
    Move-Item -LiteralPath $partial -Destination $Target
}

$mediaUrl = 'https://upload.wikimedia.org/wikipedia/commons/2/20/Drone_flight_over_park.webm'
$mediaHash = '3662CAA3EBA91332D39CFDA5E56C362B653FE1D5AE71F7F0BC3037D32DE04686'
Get-VerifiedAsset $mediaUrl (Join-Path $root 'data/drone-park.webm') $mediaHash

if ($WithAuditPhoto) {
    $photoUrl = 'https://upload.wikimedia.org/wikipedia/commons/9/97/ClosedRoad.jpg'
    $photoHash = 'CF36930B2CEA5182720C7D1EF6BDD65FAC27B787C6DB53EB809DCC3B8E3598BD'
    Get-VerifiedAsset $photoUrl (Join-Path $root 'data/closed-road-audit.jpg') $photoHash
}

if ($WithModel) {
    $modelDir = Join-Path $root '.cache/sentineliq-vlm'
    $repo = 'https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/resolve/main'
    $archive = Join-Path $modelDir 'llama.zip'
    $archiveUrl = 'https://github.com/ggml-org/llama.cpp/releases/download/b12925/llama-b12925-bin-win-cpu-x64.zip'
    Get-VerifiedAsset $archiveUrl $archive 'BB77C3C30E86952E6D049F3CCFEA9B87D7C8A68E43F69CD46BE1A24930307C55'
    $weights = 'SmolVLM2-256M-Video-Instruct-Q4_K_M.gguf'
    $projector = 'mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf'
    Get-VerifiedAsset "$repo/$weights" (Join-Path $modelDir $weights) '159DE7DB92A9F5817C05ED2527FC7CA223939E7CCA06589051FC34D5DCA1CFFA'
    Get-VerifiedAsset "$repo/$projector" (Join-Path $modelDir $projector) '05D5751132244A6EBD64CBA9B34898C0D874B2CB78159D758E1D4DA3AAD91581'
    $runtime = Join-Path $modelDir 'runtime'
    if (!(Test-Path -LiteralPath (Join-Path $runtime 'llama-server.exe'))) {
        Expand-Archive -LiteralPath $archive -DestinationPath $runtime
    }
}
