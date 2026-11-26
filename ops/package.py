"""Build the portable source and fixture release and verify every archived member."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
FOLDERS=("web","frontend","fixtures","reports","evaluation","tests","infra","ops")
ROOT_FILES=("README.md","North-Quay-Revision.html","North-Quay-Case-Study.html","Start-North-Quay.cmd","requirements.txt","package.json","tsconfig.json","Dockerfile","Dockerfile.aws",".dockerignore",".gitignore")
def members():
    files=set(ROOT.glob("*.py"))|set(ROOT.glob("compose*.yaml"))|{ROOT/name for name in ROOT_FILES}
    for folder in FOLDERS:
        for path in (ROOT/folder).rglob("*"):
            if not path.is_file() or any(p.startswith(".") or p=="__pycache__" for p in path.relative_to(ROOT).parts):
                continue
            if "node_modules" in path.parts or path.suffix in {".tfstate",".tfvars",".pem",".key",".pyc",".plan"} or ".tfstate." in path.name or path.name.endswith(".tfvars.json"):
                continue
            files.add(path)
    return sorted(files)

def build(destination):
    destination.parent.mkdir(exist_ok=True,parents=True)
    files=members()
    with ZipFile(destination,"w",compression=ZIP_DEFLATED,compresslevel=7) as z:
        for f in files:
            z.write(f,"north-quay/"+f.relative_to(ROOT).as_posix())
    with ZipFile(destination) as z:
        if z.testzip():raise RuntimeError("Archive CRC mismatch")
        for f in files:
            if z.read("north-quay/"+f.relative_to(ROOT).as_posix())!=f.read_bytes():
                raise RuntimeError(f"Archive source mismatch: {f.name}")
    print(f"{len(files)} verified files, {destination.stat().st_size} bytes, SHA-256 {hashlib.sha256(destination.read_bytes()).hexdigest()}")

if __name__=="__main__":
    build(Path(sys.argv[1]).resolve())

