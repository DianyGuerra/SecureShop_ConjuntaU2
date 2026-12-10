param(
    [string]$OutputDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) '.tls')
)

$ErrorActionPreference = 'Stop'
$openssl = Get-Command openssl -CommandType Application -ErrorAction Stop | Select-Object -First 1

function Invoke-OpenSsl {
    & $openssl.Source @args
    if ($LASTEXITCODE -ne 0) {
        throw "OpenSSL terminó con código $LASTEXITCODE."
    }
}

if (Test-Path -LiteralPath $OutputDirectory) {
    throw "El directorio TLS ya existe. Elige otro directorio para preparar la rotación."
}

$stage = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) "secureshop-tls-$([guid]::NewGuid())")
try {
    $ca = Join-Path $stage.FullName 'ca.crt'
    $caKey = Join-Path $stage.FullName 'ca.key'
    Invoke-OpenSsl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 -subj '/CN=SecureShop Internal CA' `
        -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' `
        -keyout $caKey -out $ca

    foreach ($service in @('users', 'products')) {
        $key = Join-Path $stage.FullName "$service.key"
        $csr = Join-Path $stage.FullName "$service.csr"
        $ext = Join-Path $stage.FullName "$service.ext"
        $cert = Join-Path $stage.FullName "$service.crt"
        @(
            "subjectAltName=DNS:$service,DNS:localhost,IP:127.0.0.1"
            'basicConstraints=critical,CA:FALSE'
            'keyUsage=critical,digitalSignature,keyEncipherment'
            'extendedKeyUsage=serverAuth'
            'subjectKeyIdentifier=hash'
            'authorityKeyIdentifier=keyid,issuer'
        ) | Set-Content -LiteralPath $ext -Encoding ascii
        Invoke-OpenSsl req -new -newkey rsa:2048 -noenc -subj "/CN=$service" -keyout $key -out $csr
        Invoke-OpenSsl x509 -req -in $csr -CA $ca -CAkey $caKey -sha256 -days 365 -extfile $ext -out $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_hostname $service $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_hostname localhost $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_ip 127.0.0.1 $cert
    }

    New-Item -ItemType Directory -Path $OutputDirectory | Out-Null
    foreach ($name in @('ca.crt', 'users.crt', 'users.key', 'products.crt', 'products.key')) {
        Copy-Item -LiteralPath (Join-Path $stage.FullName $name) -Destination $OutputDirectory
    }
    Write-Output "Certificados verificados en $OutputDirectory"
}
finally {
    Get-ChildItem -LiteralPath $stage.FullName -File | Remove-Item
    Remove-Item -LiteralPath $stage.FullName
}
