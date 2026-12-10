#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
output=${1:-"$root/.tls"}
ca_key_file=${2:-}
command -v openssl >/dev/null 2>&1 || { echo 'Se requiere OpenSSL 3 en PATH.' >&2; exit 1; }
umask 077
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 1' HUP INT TERM

if [ -e "$output" ]; then
    set --
    for service in orders gateway; do
        if [ -f "$output/$service.crt" ] && [ -f "$output/$service.key" ]; then
            continue
        fi
        if [ -e "$output/$service.crt" ] || [ -e "$output/$service.key" ]; then
            echo "El par TLS de $service está incompleto." >&2
            exit 1
        fi
        set -- "$@" "$service"
    done
    if [ "$#" -eq 0 ]; then
        echo "Ya existen los pares TLS de Órdenes y del gateway en $output"
        exit 0
    fi
    if [ ! -f "$ca_key_file" ]; then
        echo 'Para ampliar la CA actual, pasa su clave como segundo argumento. Para rotar, usa un directorio nuevo.' >&2
        exit 1
    fi
    ca="$output/ca.crt"
    ca_key="$ca_key_file"
    cert_pub=$(openssl x509 -in "$ca" -pubkey -noout)
    signer_pub=$(openssl pkey -in "$ca_key" -pubout)
    if [ "$cert_pub" != "$signer_pub" ]; then
        echo 'La clave de firma no corresponde al certificado de la CA.' >&2
        exit 1
    fi
else
    set -- users products orders gateway
    ca="$stage/ca.crt"
    ca_key="$stage/ca.key"
    openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 \
        -subj '/CN=SecureShop Internal CA' \
        -addext 'basicConstraints=critical,CA:TRUE' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' \
        -keyout "$ca_key" -out "$ca"
    if [ -n "$ca_key_file" ]; then
        if [ -e "$ca_key_file" ]; then
            echo 'El archivo de respaldo de la CA ya existe.' >&2
            exit 1
        fi
        openssl pkey -in "$ca_key" -aes-256-cbc -out "$ca_key_file"
    fi
fi

for service do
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
    serial=$(openssl rand -hex 16)
    openssl x509 -req -in "$stage/$service.csr" -CA "$ca" \
        -CAkey "$ca_key" -set_serial "0x$serial" -sha256 -days 365 \
        -extfile "$stage/$service.ext" -out "$stage/$service.crt"
    openssl verify -CAfile "$ca" -verify_hostname "$service" "$stage/$service.crt"
    openssl verify -CAfile "$ca" -verify_hostname localhost "$stage/$service.crt"
    openssl verify -CAfile "$ca" -verify_ip 127.0.0.1 "$stage/$service.crt"
done

# Docker secrets are mounted read-only; the non-root API processes must read keys.
# Keep the enclosing directory restricted to the operator on the host.
if [ ! -d "$output" ]; then
    mkdir -- "$output"
    cp -- "$ca" "$output/ca.crt"
    chmod 644 "$output/ca.crt"
fi
for service do
    cp -- "$stage/$service.crt" "$stage/$service.key" "$output/"
    chmod 644 "$output/$service.crt" "$output/$service.key"
done
echo "Certificados verificados en $output"
