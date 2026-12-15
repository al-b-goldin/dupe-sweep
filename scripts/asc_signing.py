#!/usr/bin/env python3
"""Makes sure everything the App Store upload needs exists, using an App Store Connect API key. Standard library only.

- the bundle ID com.albgoldin.dupesweep (macOS)
- an "Apple Distribution" and a "Mac Installer Distribution" certificate, with their private keys in the login keychain
- a Mac App Store provisioning profile, saved to dist/mas-profile.provisionprofile
- reports whether the app record exists in App Store Connect (Apple's API cannot create one)

Reads ASC_KEY_ID, ASC_ISSUER_ID from the environment (build_mas.sh loads ~/.appstoreconnect/dupesweep.env)
and the key from ~/.appstoreconnect/private_keys/AuthKey_<ASC_KEY_ID>.p8.
Run alone with --check to only report what exists.
"""
import base64, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

# Any app: set ASC_BUNDLE_ID and ASC_APP_NAME (defaults are Dupe Sweep). The key and the two certificates are team-wide.
BUNDLE_ID = os.environ.get("ASC_BUNDLE_ID", "com.albgoldin.dupesweep")
APP_NAME = os.environ.get("ASC_APP_NAME", "Dupe Sweep")
API = "https://api.appstoreconnect.apple.com/v1"
ROOT = Path(__file__).resolve().parent.parent
PROFILE_OUT = Path(os.environ.get("ASC_PROFILE_OUT", ROOT / "dist" / "mas-profile.provisionprofile"))
KEYCHAIN = str(Path.home() / "Library/Keychains/login.keychain-db")
STORE = Path.home() / ".appstoreconnect" / "signing"   # private keys of the certificates, 0700
CERT_KINDS = {"DISTRIBUTION": "Apple Distribution", "MAC_INSTALLER_DISTRIBUTION": "Mac Installer Distribution"}


def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def der_to_raw(sig: bytes) -> bytes:
    """openssl writes ECDSA signatures as DER; a JWT needs r and s as 32 bytes each."""
    i = 2 + (1 if sig[1] & 0x80 else 0)
    out = b""
    for _ in range(2):
        assert sig[i] == 0x02
        n = sig[i + 1]; v = sig[i + 2:i + 2 + n]; i += 2 + n
        out += v.lstrip(b"\0").rjust(32, b"\0")
    return out


def token() -> str:
    kid, iss = os.environ["ASC_KEY_ID"], os.environ["ASC_ISSUER_ID"]
    key = Path.home() / ".appstoreconnect" / "private_keys" / f"AuthKey_{kid}.p8"
    head = b64url(json.dumps({"alg": "ES256", "kid": kid, "typ": "JWT"}).encode())
    now = int(time.time())
    body = b64url(json.dumps({"iss": iss, "iat": now, "exp": now + 1000, "aud": "appstoreconnect-v1"}).encode())
    msg = f"{head}.{body}".encode()
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)], input=msg, capture_output=True, check=True).stdout
    return f"{head}.{body}.{b64url(der_to_raw(sig))}"


def call(method: str, path: str, body=None):
    url = path if path.startswith("http") else API + path
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        sys.exit(f"App Store Connect said {e.code} for {method} {path}: {e.read().decode()[:600]}")


# Apple names the installer identity "3rd Party Mac Developer Installer" in the keychain, not "Mac Installer Distribution".
KEYCHAIN_NAMES = {"Mac Installer Distribution": ("Mac Installer Distribution", "3rd Party Mac Developer Installer")}


def keychain_has(common_prefix: str) -> bool:
    out = subprocess.run(["security", "find-identity", "-v"], capture_output=True, text=True).stdout
    return any(f'"{n}:' in out for n in KEYCHAIN_NAMES.get(common_prefix, (common_prefix,)))


def ensure_wwdr():
    out = subprocess.run(["security", "find-certificate", "-a", "-c", "Apple Worldwide Developer Relations", "-p"],
                         capture_output=True, text=True).stdout
    names = subprocess.run(["security", "find-certificate", "-a", "-c", "Worldwide Developer Relations"],
                           capture_output=True, text=True).stdout
    if "G3" in names:
        return
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "AppleWWDRCAG3.cer"
        urllib.request.urlretrieve("https://www.apple.com/certificateauthority/AppleWWDRCAG3.cer", f)
        subprocess.run(["security", "import", str(f), "-k", KEYCHAIN], check=True)


def ensure_bundle_id() -> str:
    r = call("GET", f"/bundleIds?filter[identifier]={BUNDLE_ID}")
    for b in r["data"]:
        if b["attributes"]["identifier"] == BUNDLE_ID:
            return b["id"]
    r = call("POST", "/bundleIds", {"data": {"type": "bundleIds", "attributes": {
        "identifier": BUNDLE_ID, "name": re.sub(r"[^A-Za-z0-9 ]", "", APP_NAME), "platform": "MAC_OS"}}})
    print("created bundle ID", BUNDLE_ID)
    return r["data"]["id"]


def ensure_cert(kind: str) -> str:
    """Returns the certificate id. Creates a new key + certificate when the keychain has no usable one."""
    label = CERT_KINDS[kind]
    certs = call("GET", f"/certificates?filter[certificateType]={kind}&limit=50")["data"]
    if keychain_has(label) and certs:
        # Use the certificate whose serial matches the keychain identity.
        ids = "".join(subprocess.run(["security", "find-certificate", "-a", "-c", n, "-p", KEYCHAIN],
                                     capture_output=True, text=True).stdout for n in KEYCHAIN_NAMES.get(label, (label,)))
        serials = set()
        for pem in ids.split("-----END CERTIFICATE-----"):
            if "BEGIN" in pem:
                s = subprocess.run(["openssl", "x509", "-noout", "-serial"], input=pem + "-----END CERTIFICATE-----\n",
                                   capture_output=True, text=True).stdout.strip().split("=")[-1].upper().lstrip("0")
                serials.add(s)
        for c in certs:
            if c["attributes"]["serialNumber"].upper().lstrip("0") in serials:
                return c["id"]
    STORE.mkdir(parents=True, exist_ok=True); os.chmod(STORE, 0o700)
    key = STORE / f"{kind}.key"
    if not key.exists():
        subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
        os.chmod(key, 0o600)
    csr = subprocess.run(["openssl", "req", "-new", "-key", str(key), "-subj", f"/CN=Dupe Sweep {kind}/C=US"],
                         capture_output=True, text=True, check=True).stdout
    r = call("POST", "/certificates", {"data": {"type": "certificates", "attributes": {
        "certificateType": kind, "csrContent": csr}}})
    der = base64.b64decode(r["data"]["attributes"]["certificateContent"])
    cer = STORE / f"{kind}.cer"; cer.write_bytes(der)
    pw = b64url(os.urandom(18))
    p12 = STORE / f"{kind}.p12"
    pem = subprocess.run(["openssl", "x509", "-inform", "DER", "-in", str(cer)], capture_output=True, check=True).stdout
    subprocess.run(["openssl", "pkcs12", "-export", "-legacy", "-inkey", str(key), "-out", str(p12), "-passout", f"pass:{pw}"],
                   input=pem, check=True, capture_output=True)
    subprocess.run(["security", "import", str(p12), "-k", KEYCHAIN, "-P", pw, "-T", "/usr/bin/codesign",
                    "-T", "/usr/bin/productbuild", "-T", "/usr/bin/productsign"], check=True)
    p12.unlink()
    print(f"created and installed certificate: {label}")
    return r["data"]["id"]


def ensure_profile(bundle: str, cert: str):
    name = f"{APP_NAME} Mac App Store"
    for p in call("GET", f"/profiles?filter[name]={urllib.request.quote(name)}&include=certificates")["data"]:
        if p["attributes"]["profileState"] == "ACTIVE":
            have = {c["id"] for c in p["relationships"]["certificates"].get("data", [])} if "data" in p["relationships"]["certificates"] else set()
            if cert in have or not have:
                PROFILE_OUT.parent.mkdir(parents=True, exist_ok=True)
                PROFILE_OUT.write_bytes(base64.b64decode(p["attributes"]["profileContent"]))
                return
        call("DELETE", f"/profiles/{p['id']}")
    r = call("POST", "/profiles", {"data": {"type": "profiles", "attributes": {"name": name, "profileType": "MAC_APP_STORE"},
        "relationships": {"bundleId": {"data": {"type": "bundleIds", "id": bundle}},
                          "certificates": {"data": [{"type": "certificates", "id": cert}]}}}})
    PROFILE_OUT.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_OUT.write_bytes(base64.b64decode(r["data"]["attributes"]["profileContent"]))
    print("created provisioning profile")


def app_record() -> bool:
    return bool(call("GET", f"/apps?filter[bundleId]={BUNDLE_ID}")["data"])


def main():
    if "--check" in sys.argv:
        print("bundle IDs:", [b["attributes"]["identifier"] for b in call("GET", "/bundleIds?limit=200")["data"]])
        print("app record for", BUNDLE_ID, ":", app_record())
        for k, label in CERT_KINDS.items():
            print(label, "in keychain:", keychain_has(label), "| on Apple:", len(call("GET", f"/certificates?filter[certificateType]={k}")["data"]))
        return
    ensure_wwdr()
    bundle = ensure_bundle_id()
    dist = ensure_cert("DISTRIBUTION")
    ensure_cert("MAC_INSTALLER_DISTRIBUTION")
    ensure_profile(bundle, dist)
    if not app_record():
        sys.exit(f"No app record for {BUNDLE_ID} in App Store Connect yet. Create it (Apps > + > New App), then run again.")
    print("signing ready")


if __name__ == "__main__":
    main()
