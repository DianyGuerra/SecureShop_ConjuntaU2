param(
    [string]$OutputDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) '.tls'),
    [string]$CaKeyFile
)

$ErrorActionPreference = 'Stop'
$openssl = Get-Command openssl -CommandType Application -ErrorAction Stop | Select-Object -First 1

function Invoke-OpenSsl {
    & $openssl.Source @args
    if ($LASTEXITCODE -ne 0) {
        throw "OpenSSL terminó con código $LASTEXITCODE."
    }
}

$existing = Test-Path -LiteralPath $OutputDirectory
if ($existing) {
    $services = @('orders', 'gateway') | Where-Object {
        $hasCert = Test-Path -LiteralPath (Join-Path $OutputDirectory "$_.crt")
        $hasKey = Test-Path -LiteralPath (Join-Path $OutputDirectory "$_.key")
        if ($hasCert -ne $hasKey) { throw "El par TLS de $_ está incompleto." }
        -not $hasCert
    }
    if (-not $services) {
        Write-Output "Ya existen los pares TLS de Órdenes y del gateway en $OutputDirectory"
        return
    }
    if (-not $CaKeyFile -or -not (Test-Path -LiteralPath $CaKeyFile -PathType Leaf)) {
        throw 'Para ampliar la CA actual, indica su clave privada con -CaKeyFile. Para rotar, usa un directorio nuevo.'
    }
}
else {
    $services = @('users', 'products', 'orders', 'gateway')
}

$stage = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) "secureshop-tls-$([guid]::NewGuid())")
try {
    $ca = Join-Path $stage.FullName 'ca.crt'
    $caKey = Join-Path $stage.FullName 'ca.key'
    if ($existing) {
        $ca = Join-Path $OutputDirectory 'ca.crt'
        $caKey = $CaKeyFile
        $certPublicKey = (Invoke-OpenSsl x509 -in $ca -pubkey -noout) -join "`n"
        $signerPublicKey = (Invoke-OpenSsl pkey -in $caKey -pubout) -join "`n"
        if ($certPublicKey -cne $signerPublicKey) {
            throw 'La clave de firma no corresponde al certificado de la CA.'
        }
    }
    else {
        Invoke-OpenSsl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 -subj '/CN=SecureShop Internal CA' `
            -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' `
            -keyout $caKey -out $ca
        if ($CaKeyFile) {
            if (Test-Path -LiteralPath $CaKeyFile) { throw 'El archivo de respaldo de la CA ya existe.' }
            Invoke-OpenSsl pkey -in $caKey -aes-256-cbc -out $CaKeyFile
        }
    }

    foreach ($service in $services) {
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
        $serial = Invoke-OpenSsl rand -hex 16
        Invoke-OpenSsl x509 -req -in $csr -CA $ca -CAkey $caKey -set_serial "0x$serial" -sha256 -days 365 -extfile $ext -out $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_hostname $service $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_hostname localhost $cert
        Invoke-OpenSsl verify -CAfile $ca -verify_ip 127.0.0.1 $cert
    }

    if (-not $existing) {
        New-Item -ItemType Directory -Path $OutputDirectory | Out-Null
        Copy-Item -LiteralPath $ca -Destination $OutputDirectory
    }
    foreach ($service in $services) {
        Copy-Item -LiteralPath (Join-Path $stage.FullName "$service.crt"), (Join-Path $stage.FullName "$service.key") -Destination $OutputDirectory
    }
    Write-Output "Certificados verificados en $OutputDirectory"
}
finally {
    Get-ChildItem -LiteralPath $stage.FullName -File | Remove-Item
    Remove-Item -LiteralPath $stage.FullName
}
