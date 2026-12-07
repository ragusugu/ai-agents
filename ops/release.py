"""Operator-only gated release management; never a model or public API action."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from production.bootstrap import read_env
from production.releases import Releases,ReleaseConfig
from production.store import Store


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('bootstrap','stage','evaluate','activate','canary','shadow','rollback','status'))
    parser.add_argument('--admin-file',required=True);parser.add_argument('--name');parser.add_argument('--config');parser.add_argument('--percent',type=int,default=5)
    args=parser.parse_args()
    store=Store(read_env(Path(args.admin_file))['DESK_DATABASE_URL'])
    try:
        releases=Releases(store,allow_initial=False)
        if args.operation=='bootstrap':
            with store.pool.connection() as c:current=c.execute("SELECT active FROM sugan_release_control WHERE namespace='desk'").fetchone()
            if current and current['active']:result=releases.gate(current['active'])
            else:
                if not args.name:raise ValueError('An immutable baseline name is required.')
                releases.stage(args.name,ReleaseConfig().model_dump());gate=releases.evaluate(args.name)
                if not gate['passed']:raise ValueError('Exact-code eval gate failed; no release activated.')
                result=releases.rollout(args.name)
        elif args.operation=='stage':
            if not args.config or not args.name:raise ValueError('Name and reviewed config JSON required.')
            result=releases.stage(args.name,json.loads(Path(args.config).read_text()))
        elif args.operation=='evaluate':result=releases.evaluate(args.name)
        elif args.operation in {'activate','canary','shadow'}:result=releases.rollout(args.name,mode='active' if args.operation=='activate' else args.operation,percent=args.percent)
        elif args.operation=='rollback':result=releases.rollback()
        else:result=releases.resolve()
        print(json.dumps(result,indent=2,default=str))
        return 1 if args.operation=='evaluate' and not result['passed'] else 0
    finally:store.close()


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:print('Release blocked: '+type(exc).__name__+'. No authority rule was relaxed.');raise SystemExit(1)
