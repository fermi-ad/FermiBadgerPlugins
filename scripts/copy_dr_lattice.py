"""Copy the Delivery Ring MAD-X lattice from an ad-lattices checkout into sim_configs/local/.

The lattice is not public (ad-lattices marks it public: false), so it stays out of this
repo: the DR simulation templates, the simulation environment's default, and the DR tests
read it from the gitignored sim_configs/local/DeliveryRing/. The version is pinned; to
update, change VERSION and SHA256 (and rerun the DR tests and checks).

Run from the repo root:
    pixi run python scripts/copy_dr_lattice.py [--ad-lattices ~/Development/ad-lattices]
"""
import argparse
import hashlib
import os
import shutil
import sys
from pathlib import Path

VERSION = "v2026.09.29"  # ad-lattices d707b82 (2026-10-14), from the lattice's author
SHA256 = "03730fc4b7c8b980"  # leading digits, checked on copy
SOURCE = f"sections/delivery-ring/models/madx/lattice/mu2e-dr-lattice-{VERSION}.madx"
DEST = Path(f"sim_configs/local/DeliveryRing/mu2e-dr-lattice-{VERSION}.madx")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ad-lattices", default=os.path.expanduser("~/Development/ad-lattices"))
    src = Path(ap.parse_args().ad_lattices) / SOURCE
    if not src.is_file():
        sys.exit(f"not found: {src} (clone fermi-ad/ad-lattices, or pass --ad-lattices)")
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if not digest.startswith(SHA256):
        sys.exit(f"{src}: SHA-256 {digest[:16]}, expected {SHA256}: a different file; check it, "
                 "then update VERSION and SHA256 here")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, DEST)
    print(f"{DEST} ({VERSION}, SHA-256 {digest[:16]})")


if __name__ == "__main__":
    main()
