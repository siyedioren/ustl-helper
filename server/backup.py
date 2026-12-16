from pathlib import Path
import sqlite3,datetime,os,shutil
os.umask(0o077)
folder=Path("/var/backups/ustl-helper")
db=Path("/var/lib/ustl-helper/campus.db")
folder.mkdir(exist_ok=True,mode=0o700)
if not db.is_file() or shutil.disk_usage(folder).free < db.stat().st_size+2**30:
    raise SystemExit("database missing or insufficient space")
target=folder/(datetime.date.today().isoformat()+".db")
temp=target.with_suffix(".tmp")
with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as src, sqlite3.connect(temp) as dest:
    src.backup(dest)
    if dest.execute("PRAGMA quick_check").fetchone()[0]!="ok":
        raise SystemExit("backup invalid")
temp.replace(target)
for previous in sorted(folder.glob("20??-??-??.db"))[:-7]:
    previous.unlink()
