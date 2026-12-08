#!/usr/local/bin/python3
"""Check Gemini with a deliberately pinned Agate certificate."""
import hashlib
import hmac
import socket
import ssl
import sys

address, hostname, fingerprint = sys.argv[1:]
# Gemini uses TOFU/self-signed certificates. Check the configured SHA-256 pin
# before sending any application data; this context is not reused for HTTPS.
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.check_hostname = False
context.verify_mode = ssl.CERT_NONE
with socket.create_connection((address, 1965), timeout=4) as raw:
    with context.wrap_socket(raw, server_hostname=hostname) as connection:
        digest = hashlib.sha256(connection.getpeercert(binary_form=True)).hexdigest()
        if not hmac.compare_digest(digest, fingerprint.lower()):
            sys.exit(1)
        connection.sendall(f'gemini://{hostname}/\r\n'.encode('ascii'))
        with connection.makefile('rb') as response:
            header = response.readline(1027)
            if not header.endswith(b'\r\n') or header[0:3] != b'20 ':
                sys.exit(1)
            if header[3:-2].split(b';', 1)[0].lower() != b'text/gemini':
                sys.exit(1)
            if not response.read(1):
                sys.exit(1)
print('OK')
