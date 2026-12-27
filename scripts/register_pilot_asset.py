"""Register one authorized asset, deriving its digest without admitting unreviewed evidence."""
import argparse,json
from pathlib import Path
from guardrails_check import asset, digest, need, Blocked

def register(media, metadata, image=False):
    need(media.is_file() and not media.is_symlink(),"asset_file_required")
    entry=dict(metadata, name=media.name, sha256=digest(media))
    return asset(entry, image)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("kind", choices=("track","scene"))
    p.add_argument("file",type=Path);p.add_argument("--metadata",type=Path)
    p.add_argument("--output",type=Path);p.add_argument("--sha-only",action="store_true")
    a=p.parse_args()
    try:
        if a.sha_only:
            need(a.file.is_file() and not a.file.is_symlink(),"asset_file_required")
            print(digest(a.file))
        else:
            need(a.metadata is not None and a.output is not None,"registration_arguments")
            if a.output.exists():raise Blocked("output_exists")
            obj=register(a.file,json.loads(a.metadata.read_text()),a.kind=="scene")
            with a.output.open("x") as f:json.dump(obj,f,indent=2,ensure_ascii=False)
    except (Blocked,ValueError,OSError) as exc:
        raise SystemExit(exc.code if isinstance(exc,Blocked) else "registration_io_or_json")
if __name__=="__main__":main()
