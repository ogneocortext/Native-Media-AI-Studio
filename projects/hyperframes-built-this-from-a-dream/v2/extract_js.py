import pathlib
import re

html = (pathlib.Path(__file__).resolve().parent / "index.html").read_text()
m = re.search(r"<script>(.*?)</script>", html, re.DOTALL)
js = m.group(1) if m else ""
out = pathlib.Path(__file__).resolve().parent / "test.js"
out.write_text(js)
print("wrote", len(js), "chars")
