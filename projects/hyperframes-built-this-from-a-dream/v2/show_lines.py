from pathlib import Path

lines = open(
    Path(__file__).resolve().parent / "test.js",
    encoding="utf-8",
).readlines()
for i in range(80, 90):
    print(f"{i + 1}: {lines[i].rstrip()}")
