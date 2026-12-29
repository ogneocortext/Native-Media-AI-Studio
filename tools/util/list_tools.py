import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
content = (ROOT / "packages" / "backend" / "app" / "adapters" / "ollama_tools.py").read_text()

functions = re.findall(r'"name": "(\w+)"', content)
print("Available tools:")
for f in functions:
    print(f"  - {f}")
