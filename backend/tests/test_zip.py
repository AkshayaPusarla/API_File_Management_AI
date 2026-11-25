
import zipfile
from pathlib import Path

zip_path = r"uploads/ddf739d62a864e4980d3849288b52d73.zip"

with zipfile.ZipFile(zip_path, "r") as archive:

    print("FILES INSIDE ZIP")
    print("=" * 50)

    for info in archive.infolist():

        if info.is_dir():
            continue

        extension = Path(info.filename).suffix.lower()

        print("Filename:", info.filename)
        print("Extension:", extension)
        print("Size:", info.file_size, "bytes")
        print("Encrypted:", bool(info.flag_bits & 0x1))
        print("-" * 50)
