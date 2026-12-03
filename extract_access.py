import base64, json, os
raw = os.environ["WIKI_AUTH_TOKEN"].strip()
val = raw[7:] if raw.startswith("base64-") else raw
pad = "=" * (-len(val) % 4)
data = json.loads(base64.urlsafe_b64decode(val + pad))
print(data["access_token"])
