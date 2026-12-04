"""Time-based one-time codes (RFC 6238; SHA-1, 6 digits, 30-second steps), standard library only.

These are the codes the platform's own authenticator method (Totp) accepts, so that tooling and the browser
assurance command can sign in as an account that has an authenticator enrolled. A secret is base32 text. The
codes and secrets are credentials: callers never print, log or store them anywhere but the private secret file.
"""

import base64
import hashlib
import hmac
import struct
import time

STEP = 30
DIGITS = 6


def code(secret, now=None, step=STEP, digits=DIGITS):
    key = base64.b32decode(secret.replace(" ", "").upper() + "=" * (-len(secret.replace(" ", "")) % 8))
    counter = int((time.time() if now is None else now) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)
