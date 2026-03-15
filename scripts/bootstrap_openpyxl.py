#!/usr/bin/env python3
"""
bootstrap_openpyxl.py — Download and install openpyxl + et_xmlfile to user site-packages.
No pip required. Uses only stdlib urllib + zipfile.
"""
import os
import sys
import site
import zipfile
import urllib.request
from pathlib import Path

WHEELS = [
    # et_xmlfile is a dependency of openpyxl
    (
        "et_xmlfile",
        "https://files.pythonhosted.org/packages/py3/e/et_xmlfile/et_xmlfile-2.0.0-py3-none-any.whl",
        "/tmp/et_xmlfile.whl",
    ),
    (
        "openpyxl",
        "https://files.pythonhosted.org/packages/c0/da/977ded879c29cbd04de313843e76868e6e13408a94ed6b987245dc7c8506/openpyxl-3.1.5-py2.py3-none-any.whl",
        "/tmp/openpyxl.whl",
    ),
]

user_site = site.getusersitepackages()
os.makedirs(user_site, exist_ok=True)
print(f"User site-packages: {user_site}")

for name, url, tmp_path in WHEELS:
    print(f"\nDownloading {name}...", end=" ", flush=True)
    try:
        urllib.request.urlretrieve(url, tmp_path)
        print(f"OK ({Path(tmp_path).stat().st_size:,} bytes)")
    except Exception as exc:
        print(f"FAILED: {exc}")
        sys.exit(1)
    print(f"Extracting {name} to {user_site}...", end=" ", flush=True)
    try:
        with zipfile.ZipFile(tmp_path) as z:
            # Only extract package dirs, skip .dist-info
            members = [m for m in z.namelist() if not m.endswith(".dist-info/") and ".dist-info/" not in m]
            for member in members:
                z.extract(member, user_site)
        print("OK")
    except Exception as exc:
        print(f"FAILED: {exc}")
        sys.exit(1)

# Verify
print("\nVerifying imports...")
# Force reload sys.path
if user_site not in sys.path:
    sys.path.insert(0, user_site)

try:
    import et_xmlfile
    print(f"  et_xmlfile: {et_xmlfile.__version__}")
except ImportError as e:
    print(f"  et_xmlfile: FAILED - {e}")

try:
    import openpyxl
    print(f"  openpyxl:   {openpyxl.__version__}")
except ImportError as e:
    print(f"  openpyxl:   FAILED - {e}")
    sys.exit(1)

print("\nBootstrap complete. openpyxl is ready.")
