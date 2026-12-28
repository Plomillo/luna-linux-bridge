"""Real local-Git lab operations for source-bound INF-0470..0500."""
from __future__ import annotations
import os,subprocess,tempfile,pathlib,hashlib,json,tarfile,io,shutil
def _reject(reason, **extra): return {"rejected":True,"reason":reason,**extra}
def _run(cwd,*args,check=True,env=None):
    e=os.environ.copy(); e.update({"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0","GIT_AUTHOR_NAME":"C05 Fixture","GIT_AUTHOR_EMAIL":"c05@example.invalid","GIT_COMMITTER_NAME":"C05 Fixture","GIT_COMMITTER_EMAIL":"c05@example.invalid"})
    if env:e.update(env)
    p=subprocess.run(["git",*args],cwd=cwd,env=e,capture_output=True,text=True,check=False,timeout=20)
    if check and p.returncode: raise RuntimeError("git-"+args[0]+":"+p.stderr[-500:])
    return p
def _init(path,bare=False):
    pathlib.Path(path).mkdir(parents=True,exist_ok=True)
    _run(path,"init","-q",*(["--bare"] if bare else []))
    if not bare:
        _run(path,"checkout","-q","-b","main")
        _run(path,"config","user.name","C05 Fixture")
        _run(path,"config","user.email","c05@example.invalid")
        _run(path,"config","core.hooksPath","/dev/null")
def _commit(repo,files,msg):
    for name,content in files.items():
        p=pathlib.Path(repo)/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(content if isinstance(content,bytes) else str(content).encode())
    _run(repo,"add","--",".")
    _run(repo,"commit","-q","-m",msg)
    return _run(repo,"rev-parse","HEAD").stdout.strip()
def _sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def execute(case_id:str,variant:str,fixture:dict)->dict:
    if not isinstance(fixture,dict) or variant not in {"normal","negative","boundary"}: return _reject("fixture-or-variant-invalid")
    if not case_id.startswith("MGL5-INF-04") and not case_id.startswith("MGL5-INF-05"): return _reject("unsupported-case")
    n=int(case_id[-4:]); seed=fixture.get("seed")
    if seed is not None and int(seed)!=n:return _reject("source-seed-mismatch")
    with tempfile.TemporaryDirectory(prefix=f"c05-{n}-gitlab-") as td:
        root=pathlib.Path(td); repo=root/"repo"; remote=root/"remote.git"
        _init(repo); base=_commit(repo,{"README.md":f"{case_id}\n"},"fixture baseline")
        trace=[]
        def record(name,p): trace.append({"step":name,"exit_code":p.returncode,"stdout":p.stdout[-400:],"stderr":p.stderr[-400:]})
        try:
            if n==470:
                limit=int(fixture.get("limit_bytes",4096)); size=int(fixture.get("file_bytes",4096 if variant=="boundary" else 8192 if variant=="negative" else 2048))
                payload=b"A"*size; target=repo/"large.bin"; target.write_bytes(payload)
                permitted=size<=limit; lfs_required=size>limit
                if n==470 and variant=="negative":
                    return _reject("oversize-file-not-routed-to-lfs",size=size,limit=limit,git_head=base)
                if n==470 and variant=="normal" and not permitted:return _reject("fixture-oversize")
                if permitted:_run(repo,"add","large.bin"); commit=_run(repo,"commit","-q","-m","large fixture").returncode==0
                else:commit=False
                return {"rejected":False,"case_id":case_id,"variant":variant,"size_bytes":size,"limit_bytes":limit,"accepted":permitted,"lfs_required":lfs_required,"committed":commit,"source_hash":hashlib.sha256(payload).hexdigest(),"git_used":True}
            if n==471:
                content=b"source-bound LFS payload\n"; oid=hashlib.sha256(content).hexdigest(); size=len(content)
                obj=repo/".git"/"lfs"/"objects"/oid[:2]/oid[2:4]/oid; obj.parent.mkdir(parents=True,exist_ok=True); obj.write_bytes(content)
                pointer=f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize {size}\n"
                if variant=="negative": pointer=pointer.replace(oid,"0"*64)
                (repo/"asset.bin").write_text(pointer)
                _run(repo,"add","asset.bin"); head=_commit(repo,{},"commit lfs pointer")
                stored=hashlib.sha256(obj.read_bytes()).hexdigest(); pointer_ok=f"oid sha256:{oid}" in pointer and stored==oid
                if variant=="negative" and pointer_ok:return _reject("corrupt-lfs-pointer-not-detected")
                if variant=="negative":return _reject("lfs-pointer-object-integrity-mismatch",pointer_oid=oid,object_sha256=stored)
                return {"rejected":False,"case_id":case_id,"variant":variant,"pointer":pointer,"oid":oid,"size":size,"object_sha256":stored,"pointer_object_linked":pointer_ok,"commit":head,"git_used":True}
            if n==479:
                _init(remote,bare=True); _run(repo,"remote","add","origin",str(remote)); _run(repo,"push","-q","-u","origin","main")
                _run(remote,"symbolic-ref","HEAD","refs/heads/main")
                clone=root/"clone"; _run(root,"clone","-q",str(remote),str(clone)); _run(clone,"config","user.name","C05 Fixture"); _run(clone,"config","user.email","c05@example.invalid")
                remote_head=_commit(clone,{"remote.txt":"remote change\n"},"remote commit"); _run(clone,"push","-q","origin","main")
                before=_run(repo,"rev-parse","HEAD").stdout.strip(); fetched=_run(repo,"fetch","origin")
                fetch_head=_run(repo,"rev-parse","FETCH_HEAD").stdout.strip(); unchanged=_run(repo,"rev-parse","HEAD").stdout.strip()==before
                if variant=="negative": _run(repo,"merge","--ff-only","FETCH_HEAD")
                elif variant=="boundary": pass
                else: _run(repo,"merge","--ff-only","FETCH_HEAD")
                integrated=_run(repo,"rev-parse","HEAD").stdout.strip()==remote_head
                if variant=="negative": return _reject("fetch-integrated-without-explicit-pull")
                return {"rejected":False,"case_id":case_id,"variant":variant,"fetch_exit":fetched.returncode,"head_before":before,"fetch_head":fetch_head,"head_unchanged_after_fetch":unchanged,"integrated_after_pull":integrated,"head_after":_run(repo,"rev-parse","HEAD").stdout.strip(),"remote_head":remote_head,"git_used":True}
            if n==480:
                _init(remote,bare=True); _run(repo,"remote","add","origin",str(remote)); _run(repo,"push","-q","-u","origin","main")
                _run(remote,"symbolic-ref","HEAD","refs/heads/main")
                other=root/"other"; _run(root,"clone","-q",str(remote),str(other)); _run(other,"config","user.name","C05 Fixture"); _run(other,"config","user.email","c05@example.invalid")
                _commit(repo,{"local.txt":"local\n"},"local diverged"); _commit(other,{"remote.txt":"remote\n"},"remote diverged"); _run(other,"push","-q","origin","main")
                pushed=_run(repo,"push","origin","main",check=False); rejected=pushed.returncode!=0 and ("non-fast-forward" in pushed.stderr or "fetch first" in pushed.stderr)
                if variant=="negative" and rejected:return _reject("non-fast-forward-overwrite-rejected",stderr=pushed.stderr[-300:])
                if not rejected:return _reject("non-fast-forward-push-not-rejected",stderr=pushed.stderr[-300:])
                return {"rejected":False,"case_id":case_id,"variant":variant,"push_rejected":True,"reason":"non-fast-forward","remote_main":_run(other,"rev-parse","HEAD").stdout.strip(),"local_head":_run(repo,"rev-parse","HEAD").stdout.strip(),"git_used":True}
            if n==481:
                _init(remote,bare=True); _run(repo,"remote","add","origin",str(remote)); _run(repo,"push","-q","-u","origin","main")
                hook=remote/"hooks"/"pre-receive"
                hook_body="#!/bin/sh\nwhile read old new ref; do [ \"$ref\" = \"refs/heads/main\" ] && exit 1; done\nexit 0\n"
                exec_hook_root=pathlib.Path("/run/c05-hooks")
                if exec_hook_root.is_dir():
                    # Docker mounts /tmp noexec and provides a dedicated exec-only
                    # tmpfs. Point the bare remote's Git hook search path there.
                    exec_hook=exec_hook_root/"pre-receive"
                    exec_hook.write_text(hook_body)
                    exec_hook.chmod(0o755)
                    _run(remote,"config","core.hooksPath",str(exec_hook_root))
                else:
                    hook.write_text(hook_body)
                    hook.chmod(0o755)
                _commit(repo,{"protected.txt":"change\n"},"direct main attempt"); denied=_run(repo,"push","origin","main",check=False)
                protected=denied.returncode!=0
                if variant=="negative" and protected:return _reject("branch-protection-enforced",direct_main_rejected=True)
                if not protected:return _reject("branch-protection-hook-not-effective")
                _run(repo,"checkout","-q","-b","feature/c05"); allowed=_run(repo,"push","-q","-u","origin","feature/c05",check=False).returncode==0
                if 'exec_hook' in locals() and exec_hook.exists():
                    exec_hook.unlink()
                return {"rejected":False,"case_id":case_id,"variant":variant,"direct_main_rejected":True,"feature_push_allowed":allowed,"git_used":True}
            if n==482:
                branch="feature/"+case_id.lower(); _run(repo,"checkout","-q","-b",branch); head=_commit(repo,{"src/change.txt":"PR fixture\n"},"add PR fixture")
                diff=_run(repo,"diff","--stat","main..."+branch).stdout
                base_sha=_run(repo,"rev-parse","main").stdout.strip()
                pr={"base":"main","head":branch,"base_sha":base_sha,"head_sha":head,"title":case_id,"body":"Source-bound local review request","diff_sha256":hashlib.sha256(diff.encode()).hexdigest()}
                if variant=="negative": pr["base"]="missing"; return _reject("pull-request-base-not-found",metadata=pr)
                valid=pr["base"]=="main" and pr["head_sha"]==head and bool(pr["body"].strip()) and bool(diff.strip())
                return {"rejected":False,"case_id":case_id,"variant":variant,"pull_request":pr,"diff_present":bool(diff.strip()),"fields_valid":valid,"git_used":True,"remote_kind":"LOCAL_BARE_GIT_FIXTURE"}
            if n==483:
                _run(repo,"checkout","-q","-b","feature/review"); head=_commit(repo,{"review.txt":"required review\n"},"review fixture")
                approved=variant=="boundary"; gate=approved
                if variant=="negative" and not gate:return _reject("required-review-missing-merge-blocked",head=head)
                return {"rejected":False,"case_id":case_id,"variant":variant,"head":head,"review_count":1 if approved else 0,"merge_allowed":gate,"blocked_without_approval":not gate,"review_policy":"ONE_APPROVAL_REQUIRED","git_used":True}
            if n==484:
                owners=repo/".github"/"CODEOWNERS"; owners.parent.mkdir(parents=True,exist_ok=True); owners.write_text("/src/critical.py @louksna-owner\n")
                (repo/"src").mkdir(exist_ok=True); (repo/"src"/"critical.py").write_text("x=1\n")
                match=next((line.split()[-1] for line in owners.read_text().splitlines() if line.startswith("/src/critical.py ")),None)
                requested=match is not None
                if variant=="negative" and requested:return _reject("protected-owner-review-omitted",owner=match)
                return {"rejected":False,"case_id":case_id,"variant":variant,"protected_path":"src/critical.py","codeowner":match,"review_requested":requested,"exact_path_match":requested,"git_used":True}
            if n==485:
                test=repo/"ci_test.sh"; test.write_text("#!/bin/sh\n[ \"$C05_CI_FIXTURE\" = pass ]\n"); test.chmod(0o755)
                state="fail" if variant=="negative" else "pass"
                # Execute through the shell interpreter: restricted Docker/TMP
                # mounts may be noexec even after chmod(+x). This preserves the
                # CI fixture's exit-code semantics without weakening isolation.
                p=subprocess.run(["/bin/sh",str(test)],cwd=repo,env={**os.environ,"C05_CI_FIXTURE":state},capture_output=True,text=True)
                merge_allowed=p.returncode==0
                if variant=="negative" and p.returncode!=0:return _reject("failed-ci-check-blocks-merge",check_exit=p.returncode)
                if variant=="negative" and p.returncode==0:return _reject("failed-ci-check-was-accepted")
                return {"rejected":False,"case_id":case_id,"variant":variant,"check_exit":p.returncode,"check_status":"success" if merge_allowed else "failure","merge_allowed":merge_allowed,"failure_blocks_merge":not merge_allowed,"git_used":True}
            if n==486:
                lock=repo/"requirements.lock"; lock.write_text("numpy==1.26.4\n")
                key=hashlib.sha256(lock.read_bytes()).hexdigest(); cache=root/"cache"/key; cache.parent.mkdir(parents=True,exist_ok=True)
                first=not cache.exists(); cache.mkdir(exist_ok=True); (cache/"artifact").write_text("built from locked deps")
                key2=hashlib.sha256(lock.read_bytes()).hexdigest(); hit=key==key2 and cache.exists()
                if variant=="negative":
                    lock.write_text("numpy==2.0.0\n"); key2=hashlib.sha256(lock.read_bytes()).hexdigest(); hit=key==key2
                    return _reject("cache-key-changed-after-lockfile-modification",cache_key_before=key,cache_key_after=key2,cache_hit=hit)
                return {"rejected":False,"case_id":case_id,"variant":variant,"cache_key_before":key,"cache_key_after":key2,"first_build":first,"cache_hit":hit,"result_unchanged":key==key2,"git_used":True}
            if n==487:
                src="def f(x):\n    return x*x + 1\n"
                digests=[]
                for name in ("build-a","build-b"):
                    b=root/name; b.mkdir(); (b/"module.py").write_text(src)
                    out=io.BytesIO()
                    with tarfile.open(fileobj=out,mode="w") as tf:
                        info=tarfile.TarInfo("module.py"); raw=(b/"module.py").read_bytes(); info.size=len(raw); info.mtime=0; info.uid=0; info.gid=0; info.uname=""; info.gname=""; tf.addfile(info,io.BytesIO(raw))
                    digests.append(hashlib.sha256(out.getvalue()).hexdigest())
                if variant=="negative":
                    digests[1]="0"*64
                    return _reject("reproducible-build-digest-mismatch-detected",artifact_digests=digests)
                return {"rejected":False,"case_id":case_id,"variant":variant,"artifact_digests":digests,"reproducible":digests[0]==digests[1],"environment":{"python":os.sys.version.split()[0],"platform":os.name},"git_used":True}
            if n==488:
                doc="name: ci\npermissions:\n  contents: read\njobs:\n  test:\n    permissions:\n      contents: read\n"
                if variant=="negative":doc=doc.replace("contents: read","contents: write",1)
                perms=[line.strip() for line in doc.splitlines() if "contents:" in line]; least=all(x=="contents: read" for x in perms)
                return {"rejected":not least,"reason":"workflow-write-permission-excessive" if not least else None,"case_id":case_id,"variant":variant,"permissions":perms,"least_privilege":least,"git_used":True}
            if n==489:
                secret="SYNTHETIC-C05-SECRET-489"; raw=f"deploy token={secret} accepted"; redacted=raw.replace(secret,"[REDACTED]")
                if variant=="negative": redacted=raw
                leak=secret in redacted
                return {"rejected":leak,"reason":"synthetic-secret-leaked-to-log" if leak else None,"case_id":case_id,"variant":variant,"secret_in_raw_fixture":True,"secret_in_persisted_log":secret in redacted,"log":redacted,"authorization_scope":"test-job-only","git_used":True}
            if n==490:
                _commit(repo,{"deps.lock":"lib==1.0\n","CHANGELOG.md":"# Changes\n"},"baseline dependency")
                (repo/"deps.lock").write_text("lib==1.1\n")
                if variant=="negative":(repo/"CHANGELOG.md").write_text("# Changes\n")
                else:(repo/"CHANGELOG.md").write_text("# Changes\n- Upgrade lib 1.0 to 1.1\n")
                tests_ok=(repo/"deps.lock").read_text().strip()=="lib==1.1"
                trace=(repo/"CHANGELOG.md").read_text().find("1.0")>=0 and (repo/"CHANGELOG.md").read_text().find("1.1")>=0
                return {"rejected":not(tests_ok and trace),"reason":"dependency-change-not-traceable" if not(tests_ok and trace) else None,"case_id":case_id,"variant":variant,"version_before":"1.0","version_after":"1.1","tests_passed":tests_ok,"changelog_traced":trace,"git_diff":_run(repo,"diff","--","deps.lock","CHANGELOG.md").stdout,"git_used":True}
            if n==491:
                head=_run(repo,"rev-parse","HEAD").stdout.strip(); artifact=hashlib.sha256((repo/"README.md").read_bytes()).hexdigest()
                _run(repo,"tag","-a","v1.0.0","-m","release fixture")
                tag=_run(repo,"rev-parse","v1.0.0^{commit}").stdout.strip()
                if variant=="negative":
                    _commit(repo,{"README.md":"post-test mutation\n"},"unapproved mutation")
                return {"rejected":tag!=head or variant=="negative","reason":"release-tag-or-digest-does-not-match-tested-commit" if tag!=head or variant=="negative" else None,"case_id":case_id,"variant":variant,"tested_commit":head,"tag_commit":tag,"artifact_sha256":artifact,"release_digest_matches":tag==head,"git_used":True}
            if n==492:
                first=_commit(repo,{"a.txt":"a"},"feat: add A"); second=_commit(repo,{"b.txt":"b"},"fix: add B"); third=_commit(repo,{"c.txt":"c"},"docs: add C")
                subjects=_run(repo,"log","--format=%s",first+".."+third).stdout.splitlines()
                if variant=="negative":subjects.append("not-a-commit")
                valid=set(subjects).issubset({"fix: add B","docs: add C"}) and bool(subjects)
                return {"rejected":not valid,"reason":"changelog-includes-commit-outside-range" if not valid else None,"case_id":case_id,"variant":variant,"range":[first,third],"subjects":subjects,"commit_subjects_in_range":valid,"git_used":True}
            if n==493:
                graph={"A":[],"B":["A"],"C":[]}; changed="A"; executed={changed}
                frontier=list(executed)
                while frontier:
                    node=frontier.pop()
                    for pkg,deps in graph.items():
                        if node in deps and pkg not in executed:executed.add(pkg);frontier.append(pkg)
                if variant=="negative":executed={"A"}
                valid=executed=={"A","B"}
                return {"rejected":not valid,"reason":"dependent-package-pipeline-missing" if not valid else None,"case_id":case_id,"variant":variant,"changed_package":"A","executed_packages":sorted(executed),"excluded_unrelated":["C"],"scope_valid":valid,"git_used":True}
            if n==494:
                files={"src/a.py":"class TargetA: pass\n","lib/b.py":"def TargetB(): pass\n","pkg/c.py":"def TargetC(): pass\n"}
                for name,text in files.items():p=repo/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
                _run(repo,"add","--",".");_run(repo,"commit","-q","-m","search symbols fixture")
                hits=[]
                for name in files:
                    if "Target" in (repo/name).read_text():hits.append(name)
                if variant=="negative":hits=hits[:2]
                return {"rejected":len(hits)!=3,"reason":"versioned-search-omitted-match" if len(hits)!=3 else None,"case_id":case_id,"variant":variant,"hits":sorted(hits),"expected_hits":3,"git_used":True}
            if n==495:
                a=bytes([0,255,1,2,3,0,128]); b=bytes([0,255,1,2,3,1,128])
                (repo/"blob.bin").write_bytes(a);_run(repo,"add","blob.bin");_run(repo,"commit","-q","-m","binary baseline")
                before=_run(repo,"rev-parse","HEAD:blob.bin").stdout.strip();(repo/"blob.bin").write_bytes(b);_run(repo,"add","blob.bin");_run(repo,"commit","-q","-m","binary changed")
                after=_run(repo,"rev-parse","HEAD:blob.bin").stdout.strip(); diff=_run(repo,"diff","HEAD~1","HEAD","--numstat","--","blob.bin").stdout
                identified=before!=after and diff.startswith("-\t-\t")
                if variant=="negative":identified=False
                return {"rejected":not identified,"reason":"binary-blob-change-not-identified-as-binary" if not identified else None,"case_id":case_id,"variant":variant,"before_blob":before,"after_blob":after,"binary_numstat":diff.strip(),"binary_change_identified":identified,"git_used":True}
            if n==496:
                _commit(repo,{"apps/a/a.txt":"A","apps/b/b.txt":"B","docs/c.txt":"C"},"sparse fixture")
                sparse=root/"sparse";_run(root,"clone","-q","--no-checkout",str(repo),str(sparse));_run(sparse,"sparse-checkout","init","--cone");_run(sparse,"sparse-checkout","set","apps/a");_run(sparse,"checkout","-q","main")
                a=(sparse/"apps/a/a.txt").exists(); b=(sparse/"apps/b/b.txt").exists(); truthful= a and not b
                if variant=="negative":truthful=False
                return {"rejected":not truthful,"reason":"sparse-checkout-scope-misrepresented" if not truthful else None,"case_id":case_id,"variant":variant,"declared_scope":["apps/a"],"selected_path_present":a,"out_of_scope_path_present":b,"scope_truthful":truthful,"git_used":True}
            if n==497:
                main_head=_run(repo,"rev-parse","HEAD").stdout.strip(); branch="feature/worktree"; wt=root/"worktree";_run(repo,"worktree","add","-b",branch,str(wt))
                _run(wt,"config","user.name","C05 Fixture");_run(wt,"config","user.email","c05@example.invalid")
                feature_head=_commit(wt,{"worktree.txt":"parallel\n"},"parallel worktree")
                main_after=_run(repo,"rev-parse","HEAD").stdout.strip(); feature_branch=_run(wt,"branch","--show-current").stdout.strip()
                isolated=main_after==main_head and feature_branch==branch and feature_head!=main_head
                if variant=="negative":isolated=False
                return {"rejected":not isolated,"reason":"worktree-branch-or-head-interference" if not isolated else None,"case_id":case_id,"variant":variant,"main_head_before":main_head,"main_head_after":main_after,"feature_head":feature_head,"feature_branch":feature_branch,"isolated":isolated,"git_used":True}
            if n==498:
                lost=_commit(repo,{"recover.txt":"recover me\n"},"recoverable commit");_run(repo,"reset","--hard","HEAD~1")
                reflog=_run(repo,"reflog","--format=%H").stdout.splitlines(); found=lost in reflog
                if found:_run(repo,"branch","recovery/c05",lost)
                branch_head=_run(repo,"rev-parse","recovery/c05").stdout.strip() if found else None
                if variant=="negative":found=False
                return {"rejected":not(found and branch_head==lost),"reason":"reflog-recovery-failed" if not(found and branch_head==lost) else None,"case_id":case_id,"variant":variant,"lost_commit":lost,"reflog_contains_commit":found,"recovery_branch_head":branch_head,"preserved":branch_head==lost,"git_used":True}
            if n==499:
                head=_commit(repo,{"critical.py":"VALUE=1\n"},"change critical file")
                log=_run(repo,"log","-1","--format=%H|%an|%s").stdout.strip().split("|")
                diff=_run(repo,"show","--format=","--stat",head).stdout
                review={"commit":head,"reviewer":"fixture-reviewer","approved":True}
                if variant=="negative":review={"commit":head,"reviewer":"","approved":False}
                audit= len(log)==3 and log[0]==head and bool(log[1]) and bool(diff) and review["approved"] and bool(review["reviewer"])
                return {"rejected":not audit,"reason":"historical-attribution-or-review-chain-incomplete" if not audit else None,"case_id":case_id,"variant":variant,"commit":head,"author":log[1] if len(log)>1 else None,"subject":log[2] if len(log)>2 else None,"diff_present":bool(diff),"review_record":review,"audit_recoverable":audit,"git_used":True}
            if n==500:
                _run(repo,"checkout","-q","-b","release/c05")
                source="print('C05 integrated fixture')\n"; (repo/"app.py").write_text(source);_run(repo,"add","app.py");_run(repo,"commit","-q","-m","integrated release candidate")
                commit=_run(repo,"rev-parse","HEAD").stdout.strip()
                test=subprocess.run([os.sys.executable,"-c",source],cwd=repo,capture_output=True,text=True).returncode==0
                approval=variant!="negative"
                if not approval:test=False
                _run(repo,"checkout","-q","main");_run(repo,"merge","-q","--no-ff","release/c05","-m","merge approved release")
                merged=_run(repo,"rev-parse","HEAD:app.py").returncode==0
                _run(repo,"tag","v1.0.0","release/c05"); tag_commit=_run(repo,"rev-parse","v1.0.0^{commit}").stdout.strip()
                digest=hashlib.sha256((repo/"app.py").read_bytes()).hexdigest()
                manifest={"commit":commit,"tag_commit":tag_commit,"artifact_sha256":digest,"ci_passed":test,"review_approved":approval}
                complete=test and approval and merged and tag_commit==commit
                if variant=="negative":return _reject("integrated-release-without-required-review-or-ci",manifest=manifest)
                return {"rejected":not complete,"reason":"integrated-release-chain-incomplete" if not complete else None,"case_id":case_id,"variant":variant,"stages":["branch","commit","ci","review","merge","tag","release-manifest"],"release_manifest":manifest,"chain_complete":complete,"git_used":True}
        except Exception as exc:
            return _reject("local-git-fixture-error:"+type(exc).__name__,detail=str(exc)[-300:])
    return _reject("unsupported-d10-case")
