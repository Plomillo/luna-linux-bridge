"""Plan-bound GitHub Git Database API with compare-and-swap ref updates."""
from __future__ import annotations
import base64, hashlib, json, re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

_SHA40=re.compile(r"^[0-9a-f]{40}$")
def _sha(data:bytes)->str:return hashlib.sha256(data).hexdigest()

@dataclass(frozen=True)
class GitObjectReceipt:
    kind:str
    sha:str
    url:str|None=None

class GitDatabaseAPI:
    def __init__(self, rest, *, owner:str, repo:str):
        if not owner or not repo or "/" in owner or "/" in repo: raise ValueError("GIT_DATABASE_REPOSITORY_INVALID")
        self.rest,self.owner,self.repo=rest,owner,repo
        self.rest.get_repository(owner,repo,operation_id="gitdb:scope:repository")
    def _path(self,suffix:str)->str:return f"/repos/{self.owner}/{self.repo}/git/{suffix.lstrip('/')}"
    def read_ref(self,ref:str,*,operation_id:str)->dict:
        if not ref or ref.startswith("/") or ".." in ref.split("/"): raise ValueError("GIT_REF_INVALID")
        r=self.rest.request("GET",self._path("ref/"+quote(ref.removeprefix("refs/"),safe="/")),operation_id=operation_id,scope="READ",required_permission="contents")
        d=r.json(); sha=d.get("object",{}).get("sha")
        if not _SHA40.fullmatch(str(sha)):raise RuntimeError("GIT_REF_OBJECT_SHA_INVALID")
        return d
    def read_blob(self,sha:str,*,operation_id:str)->dict:
        if not _SHA40.fullmatch(sha):raise ValueError("GIT_BLOB_SHA_INVALID")
        r=self.rest.request("GET",self._path("blobs/"+sha),operation_id=operation_id,scope="READ",required_permission="contents")
        d=r.json()
        if d.get("sha")!=sha:raise RuntimeError("GIT_BLOB_IDENTITY_MISMATCH")
        return d
    def create_blob(self,content:bytes,*,operation_id:str,encoding:str="base64")->GitObjectReceipt:
        if encoding!="base64":raise ValueError("GIT_BLOB_ENCODING_UNSUPPORTED")
        body={"content":base64.b64encode(content).decode("ascii"),"encoding":"base64"}
        r=self.rest.request("POST",self._path("blobs"),operation_id=operation_id,scope="WRITE",json_body=body,
            required_permission="contents",permission_level="write")
        d=r.json(); sha=d.get("sha")
        if not _SHA40.fullmatch(str(sha)):raise RuntimeError("GIT_BLOB_CREATE_SHA_INVALID")
        return GitObjectReceipt("blob",sha,d.get("url"))
    def read_tree(self,sha:str,*,operation_id:str)->dict:
        if not _SHA40.fullmatch(sha):raise ValueError("GIT_TREE_SHA_INVALID")
        r=self.rest.request("GET",self._path("trees/"+sha),operation_id=operation_id,scope="READ",required_permission="contents")
        d=r.json()
        if d.get("sha")!=sha:raise RuntimeError("GIT_TREE_IDENTITY_MISMATCH")
        return d
    def create_tree(self,entries:list[dict],*,base_tree:str|None,operation_id:str)->GitObjectReceipt:
        if not entries or len(entries)>1000:raise ValueError("GIT_TREE_ENTRY_COUNT_INVALID")
        for item in entries:
            if not isinstance(item,dict) or item.get("type") not in {"blob","tree","commit"} or not _SHA40.fullmatch(str(item.get("sha",""))) or not isinstance(item.get("path"),str) or item["path"].startswith("/") or ".." in item["path"].split("/"):
                raise ValueError("GIT_TREE_ENTRY_INVALID")
        if base_tree is not None and not _SHA40.fullmatch(base_tree):raise ValueError("GIT_BASE_TREE_SHA_INVALID")
        body={"tree":entries}
        if base_tree:body["base_tree"]=base_tree
        r=self.rest.request("POST",self._path("trees"),operation_id=operation_id,scope="WRITE",json_body=body,
            required_permission="contents",permission_level="write")
        d=r.json(); sha=d.get("sha")
        if not _SHA40.fullmatch(str(sha)):raise RuntimeError("GIT_TREE_CREATE_SHA_INVALID")
        return GitObjectReceipt("tree",sha,d.get("url"))
    def create_commit(self,message:str,tree_sha:str,parents:list[str],*,operation_id:str,author:dict|None=None,committer:dict|None=None)->GitObjectReceipt:
        if not message.strip() or not _SHA40.fullmatch(tree_sha) or not parents or any(not _SHA40.fullmatch(x) for x in parents):
            raise ValueError("GIT_COMMIT_INPUT_INVALID")
        body={"message":message,"tree":tree_sha,"parents":parents}
        if author:body["author"]=author
        if committer:body["committer"]=committer
        r=self.rest.request("POST",self._path("commits"),operation_id=operation_id,scope="WRITE",json_body=body,
            required_permission="contents",permission_level="write")
        d=r.json(); sha=d.get("sha")
        if not _SHA40.fullmatch(str(sha)):raise RuntimeError("GIT_COMMIT_CREATE_SHA_INVALID")
        return GitObjectReceipt("commit",sha,d.get("url"))
    def read_commit(self,sha:str,*,operation_id:str)->dict:
        if not _SHA40.fullmatch(sha):raise ValueError("GIT_COMMIT_SHA_INVALID")
        r=self.rest.request("GET",self._path("commits/"+sha),operation_id=operation_id,scope="READ",required_permission="contents")
        d=r.json()
        if d.get("sha")!=sha:raise RuntimeError("GIT_COMMIT_IDENTITY_MISMATCH")
        return d
    def create_ref(self,ref:str,sha:str,*,operation_id:str)->dict:
        if not ref.startswith("refs/heads/") or not _SHA40.fullmatch(sha):raise ValueError("GIT_CREATE_REF_INPUT_INVALID")
        r=self.rest.request("POST",self._path("refs"),operation_id=operation_id,scope="WRITE",json_body={"ref":ref,"sha":sha},
            required_permission="contents",permission_level="write")
        d=r.json()
        if d.get("ref")!=ref or d.get("object",{}).get("sha")!=sha:raise RuntimeError("GIT_CREATE_REF_VERIFY_FAILED")
        return d
    def update_ref(self,ref:str,sha:str,*,expected_old_sha:str,operation_id:str)->dict:
        if not ref.startswith("refs/heads/") or not _SHA40.fullmatch(sha) or not _SHA40.fullmatch(expected_old_sha):raise ValueError("GIT_UPDATE_REF_INPUT_INVALID")
        current=self.read_ref(ref,operation_id=operation_id+":precondition")
        if current["object"]["sha"]!=expected_old_sha:raise RuntimeError("GIT_REF_CONCURRENT_MODIFICATION")
        # force=False is mandatory. Any concurrent update is rejected by GitHub.
        r=self.rest.request("PATCH",self._path("refs/"+quote(ref.removeprefix("refs/"),safe="/")),
            operation_id=operation_id,scope="WRITE",json_body={"sha":sha,"force":False},
            required_permission="contents",permission_level="write")
        d=r.json()
        if d.get("object",{}).get("sha")!=sha:raise RuntimeError("GIT_UPDATE_REF_POSTCONDITION_FAILED")
        verified=self.read_ref(ref,operation_id=operation_id+":verify")
        if verified["object"]["sha"]!=sha:raise RuntimeError("GIT_UPDATE_REF_READBACK_MISMATCH")
        return d
    def publish_tree(self,*,branch:str,expected_head:str,entries:list[dict],message:str,operation_id:str,author:dict|None=None)->dict:
        if not branch or "/" in branch and branch.startswith("/"):raise ValueError("GIT_BRANCH_INVALID")
        ref="refs/heads/"+branch
        before=self.read_ref(ref,operation_id=operation_id+":read-current")
        if before["object"]["sha"]!=expected_head:raise RuntimeError("GIT_REF_CONCURRENT_MODIFICATION")
        parent=self.read_commit(expected_head,operation_id=operation_id+":read-parent")
        tree=self.create_tree(entries,base_tree=parent["tree"]["sha"],operation_id=operation_id+":tree")
        commit=self.create_commit(message,tree.sha,[expected_head],operation_id=operation_id+":commit",author=author,committer=author)
        self.update_ref(ref,commit.sha,expected_old_sha=expected_head,operation_id=operation_id+":update-ref")
        verified=self.read_commit(commit.sha,operation_id=operation_id+":verify-commit")
        if verified.get("tree",{}).get("sha")!=tree.sha or [x.get("sha") for x in verified.get("parents",[])]!=[expected_head]:
            raise RuntimeError("GIT_COMMIT_GRAPH_VERIFICATION_FAILED")
        return {"branch":branch,"previous_commit":expected_head,"commit_sha":commit.sha,"tree_sha":tree.sha,"verified":True}
    def compare(self,base:str,head:str,*,operation_id:str)->dict:
        return self.rest.compare_commits(self.owner,self.repo,base,head,operation_id=operation_id)
    def history(self,path:str|None=None,*,operation_id:str)->list[dict]:
        params={"path":path} if path else None
        return self.rest.paginate(self._path("commits"),operation_id=operation_id,params=params,max_pages=100)
    def list_tags(self,*,operation_id:str)->list[dict]:
        return self.rest.paginate(f"/repos/{self.owner}/{self.repo}/tags",operation_id=operation_id,max_pages=100)
    def list_branches(self,*,operation_id:str)->list[dict]:
        return self.rest.paginate(f"/repos/{self.owner}/{self.repo}/branches",operation_id=operation_id,max_pages=100)
