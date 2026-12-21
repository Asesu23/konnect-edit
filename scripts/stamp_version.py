import sys
from pathlib import Path

version, repository = sys.argv[1], sys.argv[2]
Path("konnect_edit/_version.py").write_text(f'VERSION = "{version}"\nREPOSITORY = "{repository}"\n')
print(f"stamped {version} for {repository}")
