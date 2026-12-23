# Instalador da Sexta-Feira para Windows (PowerShell 5+)
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -ApiKey "nvapi-..."
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -ApiKey "..." -WithOllama
param(
  [string]$ApiKey = "",
  [switch]$WithOllama,
  [switch]$Minimal,
  [string]$Repo = "https://github.com/kokimotoghot/sexta-feira.git"
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "=== Sexta-Feira: instalador ===" -ForegroundColor Red

# 1. uv (gerenciador de Python/ferramentas)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "Instalando uv..."
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
} else {
  Write-Host "uv encontrado: $(uv --version)"
}

# 2. Instala a Sexta-Feira como ferramenta global (comando `sexta`)
$spec = if ($Minimal) { "sexta-feira @ git+$Repo" } else { "sexta-feira[full] @ git+$Repo" }
Write-Host "Instalando $spec ..."
uv tool install --force $spec
uv tool update-shell 2>$null

# 3. Pasta de configuracao (~/.sexta) e .env
$homeDir = Join-Path $env:USERPROFILE ".sexta"
New-Item -ItemType Directory -Force -Path $homeDir | Out-Null
$envFile = Join-Path $homeDir ".env"
if (-not (Test-Path $envFile)) {
  $template = Invoke-WebRequest -UseBasicParsing "$($Repo -replace '\.git$','')/raw/main/.env.example"
  [System.IO.File]::WriteAllText($envFile, $template.Content, [System.Text.Encoding]::UTF8)
  Write-Host "Criado $envFile (edite e coloque sua chave NVIDIA)."
}
if ($ApiKey) {
  $content = Get-Content $envFile -Raw
  if ($content -match "(?m)^NVIDIA_API_KEY=.*$") {
    $content = $content -replace "(?m)^NVIDIA_API_KEY=.*$", "NVIDIA_API_KEY=$ApiKey"
  } else {
    $content += "`nNVIDIA_API_KEY=$ApiKey`n"
  }
  [System.IO.File]::WriteAllText($envFile, $content, [System.Text.Encoding]::UTF8)
  Write-Host "Chave NVIDIA gravada em $envFile."
}

# 4. Voz masculina local (Piper)
$sexta = Join-Path $env:USERPROFILE ".local\bin\sexta.exe"
if (-not (Test-Path $sexta)) { $sexta = "sexta" }
Write-Host "Baixando a voz local (Piper pt_BR-faber-medium)..."
& $sexta voice-download

# 5. Ollama (opcional, cerebro local offline)
if ($WithOllama) {
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando Ollama..."
    winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
    $env:Path = "$env:LOCALAPPDATA\Programs\Ollama;$env:Path"
  }
  Write-Host "Baixando modelo local qwen3.5:2b (uns 2 GB)..."
  ollama pull qwen3.5:2b
}

Write-Host ""
Write-Host "Pronto! Para usar:" -ForegroundColor Green
Write-Host "  sexta ask ""que horas sao?""     pergunta uma vez"
Write-Host "  sexta serve                   painel web/API em http://127.0.0.1:8100"
Write-Host "  sexta desktop                 orbe flutuante + voz"
Write-Host "  sexta doctor                  diagnostico"
Write-Host ""
Write-Host "Edite $envFile para configurar chaves, webhook e Telegram."
