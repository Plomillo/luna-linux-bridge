#!/usr/bin/env python3
"""Queue supervisor: wake Qwen4 only for authorized work, then release it."""
from __future__ import annotations
import argparse, json, os, signal, subprocess, sys, threading, time, urllib.request
from pathlib import Path
import luna_task_runtime as rt
from luna_platform import ModelLifecycle
from luna_supervisor_guard import task_lease, recover_stale_tasks, probe_model
from qwen3_omni_qwen4_core import CoreError, _acquire_model_operation_lock, _release_model_operation_lock
STOP=False
AUTO_RETRY_LIMIT=2
AUTO_RETRY_BASE_SECONDS=5
lifecycle=ModelLifecycle(rt.STATE)

def stop_signal(signum, frame):
    global STOP
    STOP=True

def systemctl(*args, timeout=330):
    if args and args[0]=='is-active':
        active=lifecycle.is_active()
        return subprocess.CompletedProcess(args,0 if active else 3,'active' if active else 'inactive')
    if args and args[0]=='start':
        code,out=lifecycle.start()
        return subprocess.CompletedProcess(args,code,out)
    if args and args[0]=='stop':
        code,out=lifecycle.stop()
        return subprocess.CompletedProcess(args,code,out)
    return subprocess.CompletedProcess(args,78,'unsupported lifecycle operation')

def unit_active():
    return lifecycle.is_active()

def healthy():
    try:
        req=urllib.request.Request(rt.MODEL+'/health')
        with urllib.request.urlopen(req,timeout=2) as r: return r.status==200
    except Exception: return False

def inference_busy():
    try:
        req=urllib.request.Request(rt.MODEL+'/slots')
        with urllib.request.urlopen(req,timeout=2) as r: slots=json.loads(r.read(1_000_000))
        return any(bool(x.get('is_processing')) for x in slots if isinstance(x,dict))
    except Exception: return True


def competing_model_active():
    """Do not load Qwen4 unless the Qwen3-Omni model service state can be observed safely."""
    # This runtime currently has an authoritative Omni-unit probe only on the
    # Debian/systemd-user backend. Unknown backends must block dispatch rather
    # than silently treating an unobservable Omni process as absent.
    if lifecycle.mode != 'systemd-user':
        return True
    try:
        p=subprocess.run(['systemctl','--user','is-active','--quiet','luna-model-qwen3-omni.service'],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        return p.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True

def monitor_inference(task_id, stop_event):
    """Append bounded progress samples without mutating the task record."""
    previous=None
    while not stop_event.wait(5):
        try:
            req=urllib.request.Request(rt.MODEL+'/slots')
            with urllib.request.urlopen(req,timeout=2) as r: slots=json.loads(r.read(1_000_000))
            for slot in slots:
                if not isinstance(slot,dict) or not slot.get('is_processing'): continue
                sample={k:slot.get(k) for k in ('id','is_processing','id_task','n_prompt_tokens','n_prompt_tokens_total','n_prompt_tokens_processed','n_prompt_tokens_cache','n_decoded','n_ctx')}
                sample['n_decoded']=slot.get('next_token',[{}])[0].get('n_decoded') if slot.get('next_token') else None
                if sample != previous:
                    rt.event('QWEN4_INFERENCE_PROGRESS',{'task_id':task_id,**sample})
                    previous=sample
        except Exception:
            continue

def retryable_failure(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 425, 429, 500, 502, 503, 504)
    if isinstance(exc, (TimeoutError, ConnectionError, ConnectionResetError, urllib.error.URLError)):
        return True
    message=f"{type(exc).__name__}: {exc}"
    return any(code in message for code in ("HTTP Error 503", "HTTP Error 502", "HTTP Error 504", "timed out", "Connection reset"))


def schedule_automatic_retry(task_id, reason):
    """Schedule at most two transient retries, only from a verified checkpoint."""
    task=rt.load_task(task_id)
    if task.get("state") != "FAILED":
        return False
    count=task.get("automatic_retry_count", 0)
    if isinstance(count, bool) or not isinstance(count, int) or count >= AUTO_RETRY_LIMIT:
        return False
    checkpoint=rt.load_checkpoint(task)
    if checkpoint is None:
        return False
    count += 1
    delay=min(60, AUTO_RETRY_BASE_SECONDS * (2 ** (count - 1)))
    task["automatic_retry_count"]=count
    task["retry_after"]=time.time() + delay
    task["last_retry_reason"]=str(reason)[:1000]
    task["state"]="AUTHORIZED"
    task["error"]=str(reason)[:1000]
    rt.save_task(task)
    rt.event("TASK_AUTO_RETRY_SCHEDULED", {"task_id":task_id,"attempt":count,"max_attempts":AUTO_RETRY_LIMIT,
        "delay_seconds":delay,"resume_round":checkpoint.get("round",0),"reason":str(reason)[:500]})
    return True


def mark_failed(task, reason):
    task['state']='FAILED'; task['error']=reason; task['checkpoint']={**(task.get('checkpoint') or {}),'at':time.time()}
    rt.save_task(task); rt.event('SUPERVISOR_TASK_FAILED',{'task_id':task['task_id'],'error':reason})

def _process_task_under_lease(task):
    task_id=task['task_id']; started_here=False
    retry_after=task.get('retry_after')
    if isinstance(retry_after,(int,float)) and not isinstance(retry_after,bool) and retry_after > time.time():
        return False
    if competing_model_active():
        return False
    # Reject stale dispatch records before touching the model lifecycle.
    fresh=rt.load_task(task_id)
    if fresh.get('state')!='AUTHORIZED':
        return False
    if unit_active():
        if not healthy(): return False
        if inference_busy(): return False
        # Adopt an idle Qwen4 service for this task and release it afterward.
        started_here=True
    else:
        result=systemctl('start','luna-model-qwen4.service',timeout=330)
        if result.returncode:
            mark_failed(task,'Qwen4 start failed: '+result.stdout[-1500:]); return True
        started_here=True
        deadline=time.monotonic()+300
        while time.monotonic()<deadline and not STOP:
            if healthy(): break
            time.sleep(1)
        if not healthy():
            mark_failed(task,'Qwen4 health timeout after service start')
            systemctl('stop','luna-model-qwen4.service',timeout=30)
            return True
    try:
        if competing_model_active():
            return False
        fresh=rt.load_task(task_id)
        if fresh['state']!='AUTHORIZED': return False
        monitor_stop=threading.Event()
        monitor=threading.Thread(target=monitor_inference,args=(task_id,monitor_stop),name='qwen4-progress',daemon=True)
        monitor.start()
        try:
            rt.worker(task_id)
        finally:
            monitor_stop.set(); monitor.join(timeout=3)
    except Exception as exc:
        print(f'[luna-supervisor] task {task_id} failed: {type(exc).__name__}: {exc}',flush=True)
        if retryable_failure(exc):
            try:
                schedule_automatic_retry(task_id, f'{type(exc).__name__}: {exc}')
            except Exception as retry_exc:
                print(f'[luna-supervisor] automatic retry denied for {task_id}: {type(retry_exc).__name__}: {retry_exc}',flush=True)
    finally:
        if started_here:
            stopped=systemctl('stop','luna-model-qwen4.service',timeout=30)
            if stopped.returncode:
                rt.event('QWEN4_RELEASE_FAILED',{'task_id':task_id,'output':stopped.stdout[-1000:]})
            else:
                rt.event('QWEN4_RELEASED',{'task_id':task_id,'reason':'task-finalized'})
    return True

def process_task(task):
    """Run one task under its per-task lease and the shared model-operation lock."""
    task_id=task.get("task_id")
    if not isinstance(task_id,str) or not task_id:
        return False
    with task_lease(rt.STATE,task_id,blocking=False) as acquired:
        if not acquired:
            return False
        try:
            model_lock_fd=_acquire_model_operation_lock()
        except CoreError as exc:
            print(f'[luna-supervisor] model operation deferred for {task_id}: {exc}',flush=True)
            return False
        try:
            return _process_task_under_lease(task)
        finally:
            _release_model_operation_lock(model_lock_fd)


def schedule_recovered_checkpoint_retries():
    """Retry only previously reconciled orphan records with a verified checkpoint."""
    scheduled=[]
    for path in sorted(rt.QUEUE.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        task_id=path.stem
        try:
            with task_lease(rt.STATE,task_id,blocking=False) as acquired:
                if not acquired:
                    continue
                task=rt.load_task(task_id)
                recovery=task.get("recovery") if isinstance(task,dict) else None
                if (task.get("state") != "FAILED" or not isinstance(recovery,dict) or
                        recovery.get("action") != "FAILED_REQUIRES_VERIFIED_CHECKPOINT_BEFORE_RETRY"):
                    continue
                if schedule_automatic_retry(task_id,"Orphaned worker recovered from durable checkpoint"):
                    scheduled.append(task_id)
        except Exception as exc:
            print(f'[luna-supervisor] recovery retry denied for {task_id}: {type(exc).__name__}: {exc}',flush=True)
    return scheduled


def recover_interrupted():
    """Reconcile stale tasks and resume prior orphan recoveries from verified checkpoints."""
    observation=probe_model(rt.MODEL)
    slots=observation.get("slots") if observation.get("healthy") else None
    recovered=recover_stale_tasks(rt.QUEUE,rt.STATE,slots=slots,event=rt.event)
    schedule_recovered_checkpoint_retries()
    return recovered

def main():
    p=argparse.ArgumentParser(); p.add_argument('--poll-interval',type=float,default=2.0); p.add_argument('--once',action='store_true'); p.add_argument('--recover',action='store_true')
    a=p.parse_args(); rt.secure_state(); signal.signal(signal.SIGTERM,stop_signal); signal.signal(signal.SIGINT,stop_signal)
    if a.recover: recover_interrupted()
    last_recovery=time.monotonic()
    print('[luna-supervisor] ready; Qwen4 remains asleep until an AUTHORIZED task exists',flush=True)
    while not STOP:
        if time.monotonic()-last_recovery >= 30:
            try: recover_interrupted()
            except Exception as exc: print(f'[luna-supervisor] recovery observation deferred: {type(exc).__name__}: {exc}',flush=True)
            last_recovery=time.monotonic()
        tasks=[]
        for path in sorted(rt.QUEUE.glob('*.json')):
            if path.is_symlink() or not path.is_file(): continue
            try:
                task=json.loads(path.read_text(encoding='utf-8'))
                if task.get('state')=='AUTHORIZED': tasks.append(task)
            except Exception as exc: print(f'[luna-supervisor] invalid queue item {path.name}: {exc}',flush=True)
        worked=False
        for task in tasks:
            if STOP: break
            try:
                if process_task(task): worked=True
            except Exception as exc: print(f'[luna-supervisor] dispatch error {task.get("task_id")}: {exc}',flush=True)
        if a.once: break
        if not worked: time.sleep(max(.5,min(a.poll_interval,30)))
    print('[luna-supervisor] stopped',flush=True)
    return 0
if __name__=='__main__': raise SystemExit(main())
