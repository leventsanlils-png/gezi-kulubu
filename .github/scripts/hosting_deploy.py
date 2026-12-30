"""Siteyi Firebase Hosting'e REST API ile yayınlar (erişim anahtarı ACCESS_TOKEN ortam değişkeninden)."""
import gzip, hashlib, json, os, sys, urllib.request, urllib.error

OLD_SITE = "inegol-gezi-kulubu"
NEW_SITE = "inegol-bursa-gezi-kulubu"
PROJECT = "inegol-gezi-kulubu"
API = "https://firebasehosting.googleapis.com/v1beta1"
TOKEN = os.environ["ACCESS_TOKEN"]
SKIP = {"firebase.json", ".firebaserc"}

def call(method, url, body=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req) as r:
            txt = r.read().decode() or "{}"
            return json.loads(txt)
    except urllib.error.HTTPError as e:
        print("HATA", method, url, e.code, e.read().decode()[:1500]); sys.exit(1)

files = {}
for root, dirs, names in os.walk("."):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for n in names:
        if n.startswith(".") or n in SKIP or n.startswith("gha-creds-"):
            continue
        p = os.path.join(root, n)
        gz = gzip.compress(open(p, "rb").read(), mtime=0)
        files["/" + os.path.relpath(p, ".").replace(os.sep, "/")] = (hashlib.sha256(gz).hexdigest(), gz)
print("Dosyalar:", sorted(files))

def try_create_site():
    req = urllib.request.Request(f"{API}/projects/{PROJECT}/sites?siteId={NEW_SITE}", data=b"{}", method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req); print("Yeni site oluşturuldu:", NEW_SITE); return True
    except urllib.error.HTTPError as e:
        msg = e.read().decode()[:400]
        if e.code == 409 or "ALREADY_EXISTS" in msg:
            print("Yeni site zaten var:", NEW_SITE); return True
        print("Yeni site oluşturulamadı (eski adres kullanılacak):", e.code, msg); return False

SITES = [OLD_SITE] + ([NEW_SITE] if try_create_site() else [])

for SITE in SITES:
    cfg = json.load(open("firebase.json"))["hosting"]
    ver = call("POST", f"{API}/sites/{SITE}/versions",
               {"config": {"headers": [{"glob": h["source"], "headers": {x["key"]: x["value"] for x in h["headers"]}} for h in cfg.get("headers", [])]}})
    name = ver["name"]; print("Sürüm:", name)
    pop = call("POST", f"{API}/{name}:populateFiles", {"files": {k: v[0] for k, v in files.items()}})
    need = set(pop.get("uploadRequiredHashes", []))
    by_hash = {v[0]: v[1] for v in files.values()}
    for h in need:
        call("POST", f"{pop['uploadUrl']}/{h}", raw=by_hash[h], ctype="application/octet-stream")
    print("Yüklenen dosya:", len(need))
    call("PATCH", f"{API}/{name}?update_mask=status", {"status": "FINALIZED"})
    rel = call("POST", f"{API}/sites/{SITE}/releases?versionName={name}", {})
    print("Yayınlandı:", rel.get("name"), "https://%s.web.app" % SITE)
    