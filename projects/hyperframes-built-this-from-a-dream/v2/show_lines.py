lines = open(
    r"D:\Backup of Important Data for Windows 11 Upgrade\Native Media AI Studio\projects/hyperframes-built-this-from-a-dream\v2\test.js",
    encoding="utf-8",
).readlines()
for i in range(80, 90):
    print(f"{i + 1}: {lines[i].rstrip()}")
