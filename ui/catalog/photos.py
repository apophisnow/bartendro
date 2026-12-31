"""Install the optional local photo pack into a newly provisioned catalog."""
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3


def apply(db, assets, public):
    for path in sorted(assets.iterdir()):
        match = re.fullmatch(r'(\d+)_(light|dark)\.(?:png|jpg|webp)', path.name)
        if not match:
            continue
        key, mode = match.groups()
        table = 'drink' if int(key) >= 1001 else 'ingredient'
        folder = public / (table + 's')
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / path.name
        if target.exists() and target.read_bytes() != path.read_bytes():
            continue
        if not target.exists():
            shutil.copyfile(path, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()[:8]
        url = f'/static/images/{table}s/{path.name}?v={digest}'
        db.execute(f"UPDATE {table} SET image_{mode}=? WHERE id=? AND coalesce(image_{mode},'')=''",
                   (url, int(key)))


if __name__ == '__main__':
    root = Path(__file__).resolve().parent.parent
    with sqlite3.connect(root / 'bartendro.db') as db:
        apply(db, root / 'catalog/photos', root / 'content/static/images')
