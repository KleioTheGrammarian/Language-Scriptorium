# Signs the Android app that was built last, and makes the key for that if there's none yet (README.md says what it's for).
# It asks for the key's password, which isn't kept anywhere.
#
#   powershell -ExecutionPolicy Bypass -File android\sign.ps1
param(
    [string]$Folder = (Join-Path $HOME 'Scriptorium key'),                              # where the key is
    [string]$Sdk = (Join-Path $PSScriptRoot '..\..\Android tools\sdk'),                 # Android's tools
    [string]$To = (Join-Path $PSScriptRoot '..\..\Scriptorium for Android'),            # where the finished app goes
    [string]$Public = (Join-Path $PSScriptRoot 'scriptorium-public.pem'),               # the key's public part, for the website
    [securestring]$Password
)
$ErrorActionPreference = 'Stop'

function Find-One([string]$What, [string[]]$Places) {
    $found = Get-ChildItem $Places -ErrorAction SilentlyContinue | Select-Object -Last 1
    if (-not $found) { throw "There's no $What here. Looked in: $($Places -join ', ')" }
    $found.FullName
}
function Get-Plain([securestring]$It) { (New-Object System.Net.NetworkCredential('', $It)).Password }
function Assert-Done([string]$What) { if ($LASTEXITCODE -ne 0) { throw "$What didn't work." } }

$keytool = Find-One 'keytool (a part of Java)' "$env:ProgramFiles\Eclipse Adoptium\jdk*\bin\keytool.exe", "$env:ProgramFiles\Java\jdk*\bin\keytool.exe"
$apksigner = Find-One 'apksigner' (Join-Path $Sdk 'build-tools\*\apksigner.bat')
$apk = Find-One 'app that was built' (Join-Path $PSScriptRoot 'app\build\outputs\apk\release\*-unsigned.apk')
$version = [regex]::Match((Get-Content (Join-Path $PSScriptRoot 'app\build.gradle') -Raw), "versionName = '([\d.]+)'").Groups[1].Value
$key = Join-Path $Folder 'scriptorium.jks'
$new = -not (Test-Path $key)

if (-not $Password) {
    if ($new) {
        Write-Host ''
        Write-Host 'This makes the key that says the Android app is yours.' -ForegroundColor Green
        Write-Host 'Choose a password for it, of at least 6 characters. Nothing shows while you type; press Enter after it.'
        while ($true) {
            $Password = Read-Host 'Password' -AsSecureString
            $again = Read-Host 'The same again' -AsSecureString
            if ((Get-Plain $Password).Length -lt 6) { Write-Host 'That is too short.' }
            elseif ((Get-Plain $Password) -cne (Get-Plain $again)) { Write-Host 'Those two are not the same.' }
            else { break }
        }
    } else { $Password = Read-Host "The key's password" -AsSecureString }
}

$env:JAVA_HOME = Split-Path (Split-Path $keytool)
$env:SCRIPTORIUM_KEY_PASSWORD = Get-Plain $Password
try {
    New-Item -ItemType Directory -Force $Folder, $To | Out-Null
    if ($new) {
        & $keytool -genkeypair -keystore $key -alias scriptorium -keyalg RSA -keysize 4096 -validity 20000 -dname 'CN=Language Scriptorium' -storepass:env SCRIPTORIUM_KEY_PASSWORD
        Assert-Done 'Making the key'
    } else {
        & $keytool -list -keystore $key -alias scriptorium -storepass:env SCRIPTORIUM_KEY_PASSWORD | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "That isn't the key's password. Nothing was changed." }
    }
    if (-not (Test-Path $Public)) {
        & $keytool -exportcert -rfc -keystore $key -alias scriptorium -file $Public -storepass:env SCRIPTORIUM_KEY_PASSWORD
        Assert-Done 'Writing its public part'
    }
    $out = Join-Path (Resolve-Path $To).Path "Scriptorium-$version.apk"
    & $apksigner sign --ks $key --ks-key-alias scriptorium --ks-pass env:SCRIPTORIUM_KEY_PASSWORD --v4-signing-enabled false --out $out $apk
    Assert-Done 'Signing the app'
    & $apksigner verify $out
    Assert-Done 'Checking the signature'
} finally { Remove-Item Env:SCRIPTORIUM_KEY_PASSWORD -ErrorAction SilentlyContinue }

Write-Host ''
Write-Host "Done. The app is $out" -ForegroundColor Green
if ($new) { Write-Host "Keep a copy of the folder '$Folder' and the password somewhere safe, away from this computer: without them the app can never be brought up to date." -ForegroundColor Yellow }
