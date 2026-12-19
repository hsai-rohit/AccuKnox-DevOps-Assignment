param(
    [string]$OpenSSL = "C:\Program Files\Git\usr\bin\openssl.exe",
    [string]$OutputDir = (Join-Path $PSScriptRoot "../../learning/wisecow-tls")
)

$ErrorActionPreference = "Stop"
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$target = [IO.Path]::GetFullPath($OutputDir)
if ($target.Equals($repo, [StringComparison]::OrdinalIgnoreCase) -or
    $target.StartsWith($repo + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "TLS material must be stored outside the Git repository."
}
if (Test-Path -LiteralPath $target) {
    throw "TLS directory already exists; refusing to overwrite: $target"
}
New-Item -ItemType Directory -Path $target | Out-Null

& $OpenSSL req -x509 -newkey rsa:3072 -sha256 -nodes -days 30 `
    -keyout "$target/ca.key" -out "$target/ca.crt" -subj "/CN=Wisecow Local CA" `
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
if ($LASTEXITCODE -ne 0) { throw "CA creation failed" }
& $OpenSSL req -new -newkey rsa:2048 -nodes -keyout "$target/wisecow.key" `
    -out "$target/wisecow.csr" -subj "/CN=wisecow.local"
if ($LASTEXITCODE -ne 0) { throw "Certificate request failed" }
@(
    "subjectAltName=DNS:wisecow.local"
    "basicConstraints=critical,CA:FALSE"
    "keyUsage=critical,digitalSignature,keyEncipherment"
    "extendedKeyUsage=serverAuth"
) | Set-Content -LiteralPath "$target/server.ext" -Encoding ascii
& $OpenSSL x509 -req -in "$target/wisecow.csr" -CA "$target/ca.crt" `
    -CAkey "$target/ca.key" -CAcreateserial -days 30 -sha256 `
    -extfile "$target/server.ext" -out "$target/wisecow.crt"
if ($LASTEXITCODE -ne 0) { throw "Certificate signing failed" }
& $OpenSSL verify -CAfile "$target/ca.crt" -verify_hostname wisecow.local "$target/wisecow.crt"
if ($LASTEXITCODE -ne 0) { throw "Certificate verification failed" }
Write-Host "Created local TLS material in $target; keep the keys private."
