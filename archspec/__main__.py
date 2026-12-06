import argparse, json, sys, tomllib
from pathlib import Path
from .core import compile_file, canonical, verify, SpecError
from .plugins import render

def main(argv=None):
    p=argparse.ArgumentParser(prog="archspec")
    subs=p.add_subparsers(dest="command",required=True)
    for cmd in ("validate","compile","generate","verify","diff"):
        s=subs.add_parser(cmd); s.add_argument("source",type=Path)
        if cmd in ("compile","generate"): s.add_argument("--out",type=Path,required=True)
        if cmd=="generate":
            s.add_argument("--plugin",action="append",required=True)
            s.add_argument("--config",type=Path)
        if cmd=="verify":
            g=s.add_mutually_exclusive_group(required=True)
            g.add_argument("--evidence",type=Path); g.add_argument("--plugin")
            s.add_argument("--config",type=Path)
            s.add_argument("--rule",action="append")
        if cmd=="diff": s.add_argument("baseline",type=Path)
    skills=subs.add_parser("skills",help="Install the ArchSpec skill into a project")
    skill_cmd=skills.add_subparsers(dest="skill_command",required=True)
    i=skill_cmd.add_parser("install",help="Install project-local Codex, OpenCode and Claude Code skills")
    i.add_argument("path",nargs="?",type=Path,help="project path")
    i.add_argument("--project",type=Path,help="project path (alternative to positional path)")
    i.add_argument("--agent",choices=["all","codex","opencode","claude"],action="append",help="repeat to select agents; default all")
    i.add_argument("--dry-run",action="store_true",help="show plan without writing")
    i.add_argument("--force",action="store_true",help="replace customized skill only after preserving a backup")
    a=p.parse_args(argv)
    try:
        if a.command=="skills":
            if bool(a.path)==bool(a.project):raise ValueError("provide exactly one project path (positional or --project)")
            from .skill_install import install
            result=install(a.project or a.path,a.agent,a.force,a.dry_run)
            print(canonical(result),end="")
            return 0
        m=compile_file(a.source)
        if a.command=="validate": print(f'Valid ArchSpec {m["version"]}: {m["system"]}')
        elif a.command=="compile":
            a.out.mkdir(parents=True,exist_ok=True); (a.out/"ir.json").write_text(canonical(m),encoding="utf-8")
        elif a.command=="generate":
            config=tomllib.loads(a.config.read_text(encoding="utf-8")) if a.config else {}
            # Generate in memory before writing. Each plugin gets a separate folder.
            outputs={}
            for name in sorted(set(a.plugin)):
                if not name.replace("-","").replace("_","").isalnum(): raise SpecError("invalid plugin name")
                outputs[name]=render(name,m,config.get(name,{}))
            for name,files in outputs.items():
                root=(a.out/name)
                root.mkdir(parents=True,exist_ok=True)
                if not root.resolve().is_relative_to(a.out.resolve()): raise SpecError("plugin output folder escapes output root")
                for filename,content in files.items():
                    f=root/filename
                    if not f.resolve().is_relative_to(root.resolve()): raise SpecError("plugin output escapes plugin folder")
                    f.parent.mkdir(parents=True,exist_ok=True); f.write_text(content,encoding="utf-8")
        elif a.command=="verify":
            if a.evidence:
                evidence=json.loads(a.evidence.read_text(encoding="utf-8"))
            else:
                config=tomllib.loads(a.config.read_text(encoding="utf-8")) if a.config else {}
                generated=render(a.plugin,m,config.get(a.plugin,{}))
                if "evidence.json" not in generated: raise SpecError("plugin does not produce evidence.json")
                evidence=json.loads(generated["evidence.json"])
            r=verify(m,evidence)
            if a.rule:
                if not set(a.rule)<=r["results"].keys(): raise SpecError("unknown verification rule")
                r["results"]={k:v for k,v in r["results"].items() if k in a.rule}
                r["selected_rules"]=sorted(set(a.rule))
            print(canonical(r),end="")
            statuses={x["status"] for x in r["results"].values()}
            return 1 if "FAIL" in statuses else 3 if "NOT_RUN" in statuses else 0
        elif a.command=="diff":
            from .plugins.diff import compare
            print(canonical(compare(compile_file(a.baseline),m)),end="")
        return 0
    except (ValueError,OSError,TypeError,AttributeError,KeyError) as e:
        print(f"archspec: {e}",file=sys.stderr); return 2
if __name__=="__main__": sys.exit(main())
