param(
    [string]$RepoUrl = "https://github.com/PauloR28/RH.git",
    [string]$Branch = "main",
    [string]$AppDir = "C:\Conecta",
    [string]$TaskName = "Conecta-RH",
    [string]$SqlServer = "localhost\SQLEXPRESS",
    [string]$SqlDatabase = "RH_Provas_C24H",
    [string]$SqlUsername = "rh_app",
    [Parameter(Mandatory = $true)][string]$SqlPassword,
    [Parameter(Mandatory = $true)][string]$GitHubToken
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Se algo falhar depois de parar a aplicacao, religa antes de sair (nunca deixar o Conecta parado).
$appParada = $false
trap {
    if ($appParada) {
        Write-Host ""
        Write-Host "ATENCAO - o deploy falhou. Religando a aplicacao ($TaskName). Confira o erro abaixo." -ForegroundColor Red
        Start-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    }
    break
}

$owner_repo = ($RepoUrl -replace "https://github.com/", "" -replace "\.git$", "")
$tempZip = Join-Path $env:TEMP "conecta-deploy.zip"
$tempExtract = Join-Path $env:TEMP "conecta-deploy-extraido"

Write-Host ""
Write-Host "== 1/6: baixando codigo mais recente ($Branch) =="
if (Test-Path $tempExtract) { Remove-Item $tempExtract -Recurse -Force }
$headers = @{ Authorization = "token $GitHubToken" }
Invoke-WebRequest -Uri "https://api.github.com/repos/$owner_repo/zipball/$Branch" -Headers $headers -OutFile $tempZip
Expand-Archive -Path $tempZip -DestinationPath $tempExtract
$sourceDir = (Get-ChildItem $tempExtract | Select-Object -First 1).FullName
Write-Host "OK - baixado em $sourceDir"

Write-Host ""
Write-Host "== 2/6: parando a aplicacao =="
$appParada = $true
Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

Write-Host ""
Write-Host "== 3/6: atualizando arquivos (preserva .env, .venv, data\private e logs) =="
if (-not (Test-Path $AppDir)) {
    New-Item -ItemType Directory -Path $AppDir | Out-Null
}
# /MIR apaga no destino tudo que nao existe no Git. data\private (uploads: CVs,
# evidencias da Monitoria, imagens, logs arquivados) e logs NUNCA podem ser apagados.
robocopy $sourceDir $AppDir /MIR /XD ".venv" ".git" (Join-Path $AppDir "data\private") (Join-Path $AppDir "logs") (Join-Path $sourceDir "data\private") (Join-Path $sourceDir "logs") /XF ".env" /R:3 /W:5 /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy falhou com codigo $LASTEXITCODE" }
Write-Host "OK - arquivos atualizados em $AppDir"
# Indicador de versao (login e tela inicial): "AAAA.MM.DD" + commit curto do branch baixado.
# O nome da pasta do zipball do GitHub termina com o hash do commit.
$commitCurto = ""
if ((Split-Path $sourceDir -Leaf) -match "-([0-9a-f]{7,40})$") { $commitCurto = $Matches[1].Substring(0, [Math]::Min(8, $Matches[1].Length)) }
# So um indicador: falha aqui nao pode interromper o deploy.
try {
    $versaoJson = '{"versao":"' + (Get-Date -Format "yyyy.MM.dd") + '","commit":"' + $commitCurto + '"}'
    [System.IO.File]::WriteAllText((Join-Path $AppDir "apps\frontend\versao.json"), $versaoJson, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "OK - versao registrada: $versaoJson"
}
catch { Write-Host "AVISO - nao foi possivel registrar a versao: $($_.Exception.Message)" -ForegroundColor Yellow }
& powershell -ExecutionPolicy Bypass -File (Join-Path $AppDir "infra\scripts\powershell\verificar-pastas-dados.ps1") -AppDir $AppDir

Write-Host ""
Write-Host "== 4/6: recriando ambiente virtual e instalando dependencias =="
$venvDir = Join-Path $AppDir ".venv"
if (Test-Path $venvDir) {
    Remove-Item $venvDir -Recurse -Force
}
python -m venv $venvDir
$venvPython = Join-Path $venvDir "Scripts\python.exe"
# No Windows o pip.exe nao pode se sobrescrever: atualizar sempre via "python -m pip".
& $venvPython -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o pip (codigo $LASTEXITCODE)." }
& $venvPython -m pip install --quiet -r (Join-Path $AppDir "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar requirements.txt (codigo $LASTEXITCODE)." }
Write-Host "OK - dependencias instaladas"

Write-Host ""
Write-Host "== 5/6: aplicando migrations pendentes (idempotente, seguro reaplicar) =="
& powershell -ExecutionPolicy Bypass -File (Join-Path $AppDir "infra\scripts\powershell\aplicar-migrations.ps1") -Server $SqlServer -Database $SqlDatabase -Username $SqlUsername -Password $SqlPassword

Write-Host ""
Write-Host "== 6/6: reiniciando a aplicacao =="
Start-ScheduledTask -TaskName $TaskName
# A porta so abre depois do import do app e do bootstrap de schema (na primeira subida apos recriar o .venv
# o Python ainda compila os .pyc), entao 5 s fixos nao bastam: tenta por ate 120 s.
$limite = (Get-Date).AddSeconds(120)
$resp = $null
while (-not $resp -and (Get-Date) -lt $limite) {
    Start-Sleep -Seconds 3
    try { $resp = Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing -TimeoutSec 10 }
    catch { $resp = $null }
}
if ($resp) {
    Write-Host "OK - aplicacao respondendo: $($resp.Content)" -ForegroundColor Green
}
else {
    $estado = (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue).State
    Write-Host "ATENCAO - aplicacao nao respondeu em /health em 120 s (tarefa ${TaskName}: $estado). Veja o conecta.log em RH_LOG_DIR." -ForegroundColor Red
    throw "Aplicacao nao respondeu em /health apos o deploy."
}

Remove-Item $tempZip -ErrorAction SilentlyContinue
Remove-Item $tempExtract -Recurse -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "Deploy concluido com sucesso." -ForegroundColor Green
