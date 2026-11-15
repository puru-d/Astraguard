from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
VERSION = "aurora-v1"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"
RUNTIME_DIR = ROOT / "data" / "runtime"
