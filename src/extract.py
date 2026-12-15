from pathlib import Path
from datetime import datetime, timezone
import requests

def download_file(url: str, destination: Path, timeout: int = 60) -> Path:
    """Download a publicly accessible file. Respect source terms and rate limits."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, timeout=timeout, headers={"User-Agent": "EgyptEconomicResearch/1.0"})
    response.raise_for_status()
    destination.write_bytes(response.content)
    return destination

def retrieval_timestamp():
    return datetime.now(timezone.utc).isoformat()
