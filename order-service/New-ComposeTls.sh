#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
output=${1:-"$root/.tls"}
command -v openssl >/dev/null 2>&1 || { echo 'Se requiere OpenSSL 3 en PATH.' >&2; exit 1; }
if [ -e "$output" ]; then
    echo 'El directorio TLS ya existe. Elige otro directorio para preparar la rotación.' >&2
    exit 1
fi
umask 077
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 1' HUP INT TERM

openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 \
    -subj '/CN=SecureShop Internal CA' \
    -addext 'basicConstraints=critical,CA:TRUE' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign' \
    -keyout "$stage/ca.key" -out "$stage/ca.crt"

for service in users products; do
    cat > "$stage/$service.ext" <<EOF
subjectAltName=DNS:$service,DNS:localhost,IP:127.0.0.1
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EOF
    openssl req -new -newkey rsa:2048 -noenc -subj "/CN=$service" \
        -keyout "$stage/$service.key" -out "$stage/$service.csr"
    openssl x509 -req -in "$stage/$service.csr" -CA "$stage/ca.crt" \
        -CAkey "$stage/ca.key" -sha256 -days 365 \
        -extfile "$stage/$service.ext" -out "$stage/$service.crt"
    openssl verify -CAfile "$stage/ca.crt" -verify_hostname "$service" "$stage/$service.crt"
    openssl verify -CAfile "$stage/ca.crt" -verify_hostname localhost "$stage/$service.crt"
    openssl verify -CAfile "$stage/ca.crt" -verify_ip 127.0.0.1 "$stage/$service.crt"
done

mkdir -- "$output"
for name in ca.crt users.crt users.key products.crt products.key; do
    cp -- "$stage/$name" "$output/$name"
done
# Docker secrets are mounted read-only; the non-root API processes must read keys.
# Keep the enclosing directory restricted to the operator on the host.
chmod 700 "$output"
chmod 644 "$output"/*
echo "Certificados verificados en $output"
