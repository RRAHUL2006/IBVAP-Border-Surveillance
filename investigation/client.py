
import os
import requests

API_URL = os.getenv("IBVAP_API_URL", "http://127.0.0.1:8000")

def investigate(question, limit=8):
    r = requests.post(
        f"{API_URL.rstrip('/')}/api/investigate",
        json={"question": question, "limit": limit},
        timeout=180
    )
    r.raise_for_status()
    return r.json()
