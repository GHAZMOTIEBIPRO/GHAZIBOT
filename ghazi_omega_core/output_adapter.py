import json
import os
import tempfile
from pathlib import Path

def save_private(result, directory):
    root=Path(directory).expanduser().resolve()
    root.mkdir(parents=True,exist_ok=True,mode=0o700)

    for parent in (root,*root.parents):
        if (parent/".git").exists():
            raise ValueError("Repository output forbidden")

    os.chmod(root,0o700)

    fd,name=tempfile.mkstemp(
        prefix="omega-",dir=root
    )

    try:
        with os.fdopen(fd,"w") as f:
            json.dump(result,f,ensure_ascii=False,
                      allow_nan=False,indent=2)
        target=root/"latest.json"
        os.replace(name,target)
        os.chmod(target,0o600)
        return target
    finally:
        if os.path.exists(name):
            os.unlink(name)

def public_status():
    return {
        "engine":"GHAZI OMEGA V2",
        "mode":"research",
        "live_market_verified":False,
        "private_data_published":False,
        "trade_ready":False
    }

def telegram_status():
    return (
        "GHAZI OMEGA V2\n"
        "المحرك البحثي مهيأ.\n"
        "البيانات الحية غير مؤكدة.\n"
        "لا توجد توصيات تنفيذية معتمدة."
    )
