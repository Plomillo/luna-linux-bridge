"""Non-destructive local Git engine with ref compare-and-swap and recovery inspection."""
from __future__ import annotations
import json, os, pathlib, re, subprocess
from dataclasses import dataclass
from typing import Sequence

_SHA=re.compile(r"^[0-9a-f]{40}$")
class GitEngineError(RuntimeError):pass
@dataclass(frozen=True)
class GitCommandResult:
    args:tuple[str,...]
    returncode:int
    stdout:str
    stderr:str

class GitEngine:
    FORBIDDEN={"reset","clean","checkout","switch","rebase","merge","push","pull","gc","prune"}
    def __init__(self,repository:str|pathlib.Path,*,allowed_branch:str):
        self.root=pathlib.Path(repository).resolve()
        self.allowed_branch=allowed_branch
        if not (self.root/".git").exists():raise ValueError("GIT_WORKTREE_REQUIRED")
        actual=self.run(["branch","--show-current"]).stdout.strip()
        if actual!=allowed_branch:raise GitEngineError("GIT_BRANCH_NOT_AUTHORIZED")
    def run(self,args:Sequence[str],*,expected_returncode:int=0)->GitCommandResult:
        if not args or args[0] in self.FORBIDDEN:raise GitEngineError("GIT_MUTATING_COMMAND_NOT_PERMITTED")
        if args[0]=="branch" and len(args)>1 and args[1] not in {"--show-current","--list","-a","-r"}:
            raise GitEngineError("GIT_BRANCH_COMMAND_NOT_PERMITTED_USE_CREATE_BRANCH")
        proc=subprocess.run(["git","-C",str(self.root),*args],text=True,capture_output=True,check=False,
            env={**os.environ,"GIT_TERMINAL_PROMPT":"0"})
        result=GitCommandResult(tuple(args),proc.returncode,proc.stdout,proc.stderr)
        if proc.returncode!=expected_returncode:raise GitEngineError(f"GIT_COMMAND_FAILED:{args[0]}:{proc.returncode}:{proc.stderr[-1000:]}")
        return result
    def status(self)->dict:
        status=self.run(["status","--porcelain=v2","--branch","--untracked-files=all"])
        branch=self.run(["branch","--show-current"]).stdout.strip()
        return {"branch":branch,"porcelain_v2":status.stdout,"clean":not any(x.startswith(("1 ","2 ","? ")) for x in status.stdout.splitlines())}
    def head(self)->str:
        value=self.run(["rev-parse","HEAD"]).stdout.strip()
        if not _SHA.fullmatch(value):raise GitEngineError("GIT_HEAD_SHA_INVALID")
        return value
    def read_ref(self,ref:str)->str|None:
        if not ref or ref.startswith("-"):raise ValueError("GIT_REF_INVALID")
        if not self.ref_exists(ref): return None
        value=self.run(["rev-parse","--verify",ref]).stdout.strip()
        if not _SHA.fullmatch(value):raise GitEngineError("GIT_REF_SHA_INVALID")
        return value
    def create_branch(self,name:str,sha:str)->str:
        if not re.fullmatch(r"[A-Za-z0-9._/-]{1,180}",name) or name.startswith("-") or ".." in name.split("/") or not _SHA.fullmatch(sha):
            raise ValueError("GIT_BRANCH_CREATE_INPUT_INVALID")
        if self.ref_exists("refs/heads/"+name):raise GitEngineError("GIT_BRANCH_ALREADY_EXISTS")
        self.run(["branch",name,sha])
        got=self.run(["rev-parse","--verify","refs/heads/"+name]).stdout.strip()
        if got!=sha:raise GitEngineError("GIT_BRANCH_CREATE_VERIFY_FAILED")
        return got
    def ref_exists(self,ref:str)->bool:
        return subprocess.run(["git","-C",str(self.root),"show-ref","--verify","--quiet",ref],capture_output=True).returncode==0
    def compare_and_swap_ref(self,ref:str,new_sha:str,expected_old_sha:str)->str:
        if not ref.startswith("refs/heads/") or not _SHA.fullmatch(new_sha) or not _SHA.fullmatch(expected_old_sha):
            raise ValueError("GIT_REF_UPDATE_INPUT_INVALID")
        current=self.run(["rev-parse","--verify",ref]).stdout.strip()
        if current!=expected_old_sha:raise GitEngineError("GIT_REF_CONCURRENT_MODIFICATION")
        self.run(["update-ref",ref,new_sha,expected_old_sha])
        actual=self.run(["rev-parse","--verify",ref]).stdout.strip()
        if actual!=new_sha:raise GitEngineError("GIT_REF_UPDATE_POSTCONDITION_FAILED")
        return actual
    def object(self,sha:str,kind:str|None=None)->dict:
        if not _SHA.fullmatch(sha):raise ValueError("GIT_OBJECT_SHA_INVALID")
        fmt="%(objectname) %(objecttype) %(objectsize)"
        row=self.run(["cat-file","-t",sha]).stdout.strip()
        if kind and row!=kind:raise GitEngineError("GIT_OBJECT_TYPE_MISMATCH")
        size=int(self.run(["cat-file","-s",sha]).stdout.strip())
        return {"sha":sha,"type":row,"size":size}
    def diff(self,base:str,head:str)->str:
        if not _SHA.fullmatch(base) or not _SHA.fullmatch(head):raise ValueError("GIT_DIFF_SHA_INVALID")
        return self.run(["diff","--no-ext-diff","--no-textconv","--no-color",base,head,"--"]).stdout
    def history(self,ref:str="HEAD",limit:int=100)->list[dict]:
        if not 1<=limit<=1000:raise ValueError("GIT_HISTORY_LIMIT_INVALID")
        rows=self.run(["log",ref,f"-n{limit}","--format=%H%x09%P%x09%an%x09%aI%x09%s"]).stdout.splitlines()
        out=[]
        for row in rows:
            cols=row.split("\t",4)
            if len(cols)==5 and _SHA.fullmatch(cols[0]):out.append({"sha":cols[0],"parents":cols[1].split() if cols[1] else [],"author":cols[2],"authored_at":cols[3],"subject":cols[4]})
        return out
    def tags(self)->list[str]:return self.run(["tag","--list","--sort=-creatordate"]).stdout.splitlines()
    def branches(self)->list[str]:return self.run(["for-each-ref","--format=%(refname:short)","refs/heads"]).stdout.splitlines()
    def verify_repository(self)->dict:
        fsck=self.run(["fsck","--full","--strict","--no-reflogs","--unreachable"],expected_returncode=0)
        return {"head":self.head(),"branch":self.allowed_branch,"fsck_status":"PASS","fsck_summary":fsck.stdout[-4000:],"status":self.status()}
    def recovery_inventory(self)->dict:
        reflog=self.run(["reflog","show","--all","--format=%H%x09%gs"]).stdout.splitlines()
        refs=self.run(["for-each-ref","--format=%(refname) %(objectname)"]).stdout.splitlines()
        return {"head":self.head(),"refs":refs,"reflog":reflog[:500],"mutation_performed":False}
