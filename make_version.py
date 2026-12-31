# يكتب version_info.txt من VERSION، لبيانات ملف exe (يشترطها التوقيع)
import re

with open("powerful_download.py", encoding="utf-8") as f:
    version = re.search(r'^VERSION = engine\.app = "([\d.]+)"', f.read(), re.M).group(1)
numbers = tuple((list(map(int, version.split("."))) + [0, 0, 0])[:4])
strings = {"CompanyName": "Max6630705", "FileDescription": "Powerful Download",
           "ProductName": "Powerful Download", "ProductVersion": version, "FileVersion": version,
           "OriginalFilename": "PowerfulDownload.exe", "LegalCopyright": "Copyright (c) 2026 Max6630705, MIT License"}
rows = ",\n".join(f"StringStruct({key!r}, {value!r})" for key, value in strings.items())
with open("version_info.txt", "w", encoding="utf-8") as f:
    f.write(f"""VSVersionInfo(
ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
kids=[StringFileInfo([StringTable('040904B0', [
{rows}])]),
VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""")
