"""Generate private settings once for a new installation."""

import os
import secrets

with os.fdopen(os.open(".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
    print("SECRET_KEY=" + secrets.token_urlsafe(64), file=f)
    print("INVITE_CODE=" + secrets.token_urlsafe(9), file=f)
    print("ALLOWED_HOSTS=localhost,127.0.0.1,[::1]", file=f)
    print("HTTPS=0", file=f)
