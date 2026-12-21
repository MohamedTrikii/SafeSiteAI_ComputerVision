import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]
for p in (SERVICE_DIR, REPO_ROOT, REPO_ROOT / "dashboard"):   # worker, shared.schemas, stream (as in the image)
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ["CAMERA_WORKER_NO_APP"] = "1"
