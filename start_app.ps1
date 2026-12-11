# GRANTHIKA — One-Step Setup & Launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  GRANTHIKA — Enterprise Launcher" -ForegroundColor Yellow
Write-Host "====================================================" -ForegroundColor Cyan

$EnvPath = Join-Path $Root "backend\.env"
$MysqlExe = "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe"
if (-not (Test-Path $MysqlExe)) {
    $cmd = Get-Command mysql -ErrorAction SilentlyContinue
    if ($cmd) { $MysqlExe = $cmd.Source } else { $MysqlExe = $null }
}

if (-not (Test-Path $EnvPath)) {
    Write-Host "`n[1/3] Configuring backend\.env for MySQL..." -ForegroundColor Green
    $dbUser = Read-Host "Enter MySQL username (press Enter for 'root')"
    if ([string]::IsNullOrWhiteSpace($dbUser)) { $dbUser = "root" }
    $secPwd = Read-Host "Enter MySQL password for '$dbUser'" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPwd)
    $dbPwd = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

    $jwtSecret = -join ((48..57) + (97..102) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
    $envContent = @"
APP_NAME=GRANTHIKA
APP_ENV=development
APP_DEBUG=true
APP_HOST=127.0.0.1
APP_PORT=8000

DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=$dbUser
DB_PASSWORD=$dbPwd
DB_NAME=smart_e_granthalaya

JWT_SECRET_KEY=$jwtSecret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7
PASSWORD_RESET_EXPIRE_MINUTES=30

CORS_ORIGINS=http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5500,http://localhost:5500
UPLOAD_DIR=../uploads
MAX_UPLOAD_SIZE_MB=25
RATE_LIMIT_REQUESTS=120
RATE_LIMIT_WINDOW_SECONDS=60
SMTP_ENABLED=false
"@
    Set-Content -Path $EnvPath -Value $envContent -Encoding UTF8
    Write-Host "Saved backend\.env" -ForegroundColor Green

    if ($MysqlExe) {
        Write-Host "`n[2/3] Initializing MySQL schema & demo seed data..." -ForegroundColor Green
        $env:MYSQL_PWD = $dbPwd
        Get-Content (Join-Path $Root "database\schema.sql") -Raw | & $MysqlExe -h 127.0.0.1 -P 3306 -u $dbUser
        Get-Content (Join-Path $Root "database\seed.sql") -Raw | & $MysqlExe -h 127.0.0.1 -P 3306 -u $dbUser smart_e_granthalaya
        Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue
        Write-Host "Database 'smart_e_granthalaya' initialized!" -ForegroundColor Green
    } else {
        Write-Warning "mysql.exe not found in PATH; backend will attempt auto-creating tables on startup."
    }
} else {
    Write-Host "`n[1/3] Found existing backend\.env" -ForegroundColor Green
}

Write-Host "`n[3/3] Starting FastAPI Server at http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process "http://127.0.0.1:8000/login.html"
Set-Location (Join-Path $Root "backend")
& ".\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000
