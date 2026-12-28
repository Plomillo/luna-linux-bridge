"""Observational local resource budget; never consumes resources to reach targets."""
from __future__ import annotations
import os,pathlib,time
from dataclasses import dataclass

@dataclass(frozen=True)
class ResourceSnapshot:
    sampled_at:float
    current_rss_bytes:int
    cgroup_memory_current:int|None
    cgroup_memory_max:int|None
    cgroup_cpu_quota_cores:float|None
    process_count:int
    target_memory_bytes:int
    target_cpu_cores:float
    within_target_capacity:bool
    artificial_reservation:bool=False

class ResourceBudget:
    def __init__(self,*,target_memory_bytes:int=1_073_741_824,target_cpu_cores:float=1.0,proc_root:str|pathlib.Path="/proc",cgroup_root:str|pathlib.Path="/sys/fs/cgroup"):
        if target_memory_bytes<=0 or target_cpu_cores<=0:raise ValueError("RESOURCE_TARGET_INVALID")
        self.proc=pathlib.Path(proc_root);self.cg=pathlib.Path(cgroup_root)
        self.target_memory=target_memory_bytes;self.target_cpu=target_cpu_cores
    def _cgroup_path(self)->pathlib.Path:
        try:
            lines=(self.proc/"self/cgroup").read_text().splitlines()
            for line in lines:
                parts=line.split(":",2)
                if len(parts)==3 and parts[0]=="0":
                    rel=pathlib.PurePosixPath(parts[2].lstrip("/"))
                    return (self.cg/pathlib.Path(*rel.parts)).resolve()
        except OSError:pass
        return self.cg
    def snapshot(self)->ResourceSnapshot:
        rss=0;count=0
        for p in self.proc.iterdir():
            if not p.name.isdigit():continue
            count+=1
            if p.name==str(os.getpid()):
                try:
                    pages=int((p/"statm").read_text().split()[1]);rss=pages*os.sysconf("SC_PAGE_SIZE")
                except (OSError,ValueError,IndexError):pass
        cg=self._cgroup_path();mem_cur=mem_max=None;cpu=None
        try:mem_cur=int((cg/"memory.current").read_text())
        except (OSError,ValueError):pass
        try:
            raw=(cg/"memory.max").read_text().strip();mem_max=None if raw=="max" else int(raw)
        except (OSError,ValueError):pass
        try:
            quota,period=(cg/"cpu.max").read_text().split()[:2]
            cpu=None if quota=="max" else int(quota)/int(period)
        except (OSError,ValueError,ZeroDivisionError):pass
        observed=mem_cur if mem_cur is not None else rss
        within=(observed<=self.target_memory and (cpu is None or cpu<=self.target_cpu))
        return ResourceSnapshot(time.time(),rss,mem_cur,mem_max,cpu,count,self.target_memory,self.target_cpu,within,False)
    def enforce_no_local_heavy_inference(self,process_args:list[str])->None:
        forbidden=("llama-server","ollama","llama-cli","vllm","text-generation-launcher","whisper.cpp-gpu")
        active=[x for x in process_args if any(tag in x.lower() for tag in forbidden)]
        if active:raise RuntimeError("LOCAL_HEAVY_INFERENCE_FORBIDDEN")
