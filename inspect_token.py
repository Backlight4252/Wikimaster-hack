import base64, json, os, sys

raw = os.environ.get("WIKI_AUTH_TOKEN", "").strip()
if not raw:
    print("WIKI_AUTH_TOKEN absent")
    sys.exit(1)

val = raw[7:] if raw.startswith("base64-") else raw
pad = "=" * (-len(val) % 4)

try:
    decoded = base64.urlsafe_b64decode(val + pad)
    data = json.loads(decoded)
except Exception as e:
    print("decode error:", e)
    sys.exit(1)

print("keys:", list(data.keys()))
for k in ("access_token", "refresh_token", "expires_at", "expires_in", "token_type"):
    v = data.get(k)
    if isinstance(v, str):
        print(f"{k}: length={len(v)} prefix={v[:6]}...")
    else:
        print(f"{k}: {v}")
