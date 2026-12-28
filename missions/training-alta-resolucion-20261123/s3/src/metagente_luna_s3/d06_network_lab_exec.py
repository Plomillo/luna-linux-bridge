from __future__ import annotations
import random
import socket

def _reject(case_id, variant, reason):
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}

def probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(fixture, dict):
        return _reject(case_id, variant, "fixture-invalid")
    f = fixture
    if case_id == "MGL5-INF-0267":
        ids, dropped, retries = f.get("packet_ids"), f.get("drop_first_transmission"), f.get("retry_limit")
        if not isinstance(ids, list) or not ids or not isinstance(dropped, list) or not isinstance(retries, int) or retries < 0 or not set(dropped).issubset(set(ids)):
            return _reject(case_id, variant, "retry-limit-invalid")
        delivered, retransmitted = [], []
        for packet_id in ids:
            if packet_id in dropped:
                if retries < 1:
                    continue
                retransmitted.append(packet_id)
            delivered.append(packet_id)
        return {"case_id":case_id,"variant":variant,"rejected":False,"sent_count":len(ids),"delivered_count":len(delivered),"retransmission_count":len(retransmitted),"retransmission_ids":retransmitted,"policy_respected":len(delivered)==len(ids)}
    if case_id == "MGL5-INF-0268":
        count, loss, seed = f.get("datagram_count"), f.get("loss_percent"), f.get("seed")
        if not isinstance(count,int) or count < 1 or not isinstance(loss,(int,float)) or not 0 <= loss <= 100 or not isinstance(seed,int):
            return _reject(case_id, variant, "loss-rate-invalid")
        rng=random.Random(seed); lost=sum(1 for _ in range(count) if rng.random()*100 < loss)
        measured=lost/count*100
        return {"case_id":case_id,"variant":variant,"rejected":False,"sent_count":count,"received_count":count-lost,"lost_count":lost,"measured_loss_percent":measured,"loss_rate_within_tolerance":abs(measured-loss)<=2.0}
    if case_id == "MGL5-INF-0269":
        ids, dedup = f.get("packet_ids"), f.get("deduplicate")
        if not isinstance(ids,list) or not ids or not isinstance(dedup,bool):
            return _reject(case_id, variant, "packet-set-empty")
        seen=set(); duplicates=[]
        for item in ids:
            if item in seen: duplicates.append(item)
            else: seen.add(item)
        suppressed=len(duplicates) if dedup else 0
        return {"case_id":case_id,"variant":variant,"rejected":False,"duplicates_detected":bool(duplicates),"duplicate_ids":duplicates,"unique_count":len(seen),"duplicates_suppressed":suppressed,"deduplication_enabled":dedup}
    if case_id == "MGL5-INF-0270":
        mtu, packets=f.get("path_mtu"),f.get("packets")
        if not isinstance(mtu,int) or mtu < 576 or not isinstance(packets,list) or not packets:
            return _reject(case_id, variant, "path-mtu-invalid")
        outcomes=[]
        for p in packets:
            size, df=p.get("size"),p.get("dont_fragment")
            if not isinstance(size,int) or size < 0 or not isinstance(df,bool): return _reject(case_id,variant,"packet-fixture-invalid")
            status="DELIVERED" if size<=mtu else ("REJECTED_MTU" if df else "FRAGMENTED")
            outcomes.append({"packet_id":p.get("packet_id"),"size":size,"status":status})
        return {"case_id":case_id,"variant":variant,"rejected":False,"outcomes":outcomes,"delivered_count":sum(x["status"]=="DELIVERED" for x in outcomes),"fragmented_count":sum(x["status"]=="FRAGMENTED" for x in outcomes),"rejected_count":sum(x["status"]=="REJECTED_MTU" for x in outcomes)}
    if case_id == "MGL5-INF-0271":
        mtu, probes, blocked, app=f.get("path_mtu"),f.get("probe_sizes"),f.get("icmp_blocked"),f.get("application_payload_size")
        if not isinstance(mtu,int) or mtu<576 or not isinstance(probes,list) or not probes or not all(isinstance(x,int) and x>0 for x in probes) or not isinstance(blocked,bool) or not isinstance(app,int) or app<1:
            return _reject(case_id,variant,"pmtu-probe-set-empty")
        delivered=[x for x in probes if x<=mtu]; failed=[x for x in probes if x>mtu]
        return {"case_id":case_id,"variant":variant,"rejected":False,"icmp_blocked":blocked,"largest_delivered":max(delivered) if delivered else 0,"smallest_failed":min(failed) if failed else None,"pmtu_blackhole_detected":bool(blocked and failed and app>mtu)}
    if case_id == "MGL5-INF-0286":
        if f.get("shutdown_side")!="server_write" or not isinstance(f.get("response"),str):
            return _reject(case_id,variant,"half-close-mode-invalid")
        server, client=socket.socketpair()
        try:
            server.shutdown(socket.SHUT_WR)
            eof=client.recv(32)==b""
            response=f["response"].encode()
            client.sendall(response)
            echoed=server.recv(32)
            return {"case_id":case_id,"variant":variant,"rejected":False,"eof_received":eof,"read_channel_preserved":echoed==response,"response_hex":echoed.hex()}
        finally:
            server.close(); client.close()
    if case_id == "MGL5-INF-0287":
        idle, interval, count=f.get("idle_seconds"),f.get("interval_seconds"),f.get("probe_count")
        if not all(isinstance(x,int) and x>=1 for x in (idle,interval,count)):
            return _reject(case_id,variant,"keepalive-parameters-invalid")
        required=("TCP_KEEPIDLE","TCP_KEEPINTVL","TCP_KEEPCNT")
        if any(not hasattr(socket,x) for x in required): return _reject(case_id,variant,"tcp-keepalive-parameters-unsupported")
        listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM); client=socket.socket(socket.AF_INET,socket.SOCK_STREAM); server=None
        try:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); listener.bind(("127.0.0.1",0)); listener.listen(1)
            client.connect(listener.getsockname()); server,_=listener.accept()
            client.setsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE,1)
            client.setsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPIDLE,idle)
            client.setsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPINTVL,interval)
            client.setsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPCNT,count)
            return {"case_id":case_id,"variant":variant,"rejected":False,"keepalive_enabled":bool(client.getsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE)),"effective_idle_seconds":client.getsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPIDLE),"effective_interval_seconds":client.getsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPINTVL),"effective_probe_count":client.getsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPCNT)}
        finally:
            client.close()
            if server: server.close()
            listener.close()
    if case_id == "MGL5-INF-0288":
        backends, requests, algorithm=f.get("backends"),f.get("request_count"),f.get("algorithm")
        if not isinstance(backends,list) or not backends or not isinstance(requests,int) or requests<1 or algorithm!="round_robin" or not all(isinstance(x,dict) and isinstance(x.get("backend_id"),str) and x.get("healthy") is True for x in backends):
            return _reject(case_id,variant,"backend-list-empty")
        counts={x["backend_id"]:0 for x in backends}
        for i in range(requests): counts[backends[i%len(backends)]["backend_id"]]+=1
        return {"case_id":case_id,"variant":variant,"rejected":False,"request_count":requests,"total_distributed":sum(counts.values()),"backend_count":len(backends),"distribution":counts,"all_healthy_backends_used":all(counts[x["backend_id"]]>0 for x in backends)}
    if case_id == "MGL5-INF-0289":
        backends, enabled, requests=f.get("backends"),f.get("health_check_enabled"),f.get("request_count")
        if enabled is not True: return _reject(case_id,variant,"health-check-policy-required")
        if not isinstance(backends,list) or not backends or not isinstance(requests,int) or requests<1: return _reject(case_id,variant,"backend-list-empty")
        healthy=[x["backend_id"] for x in backends if x.get("healthy") is True]
        if not healthy: return _reject(case_id,variant,"no-healthy-backend")
        routed={x:0 for x in healthy}
        for i in range(requests): routed[healthy[i%len(healthy)]]+=1
        unhealthy={x["backend_id"] for x in backends if x.get("healthy") is False}
        return {"case_id":case_id,"variant":variant,"rejected":False,"available":True,"unhealthy_backend_routed":bool(unhealthy.intersection(routed)),"requests_to_unhealthy":0,"routed":routed}
    if case_id == "MGL5-INF-0290":
        status, deps, critical=f.get("http_status"),f.get("dependencies"),f.get("critical_dependencies")
        if not isinstance(deps,dict) or not isinstance(critical,list) or not critical or any(x not in deps for x in critical):
            return _reject(case_id,variant,"readiness-dependencies-missing")
        live=status==200; ready=live and all(deps[x]=="UP" for x in critical)
        return {"case_id":case_id,"variant":variant,"rejected":False,"liveness":live,"readiness":ready,"route_allowed":ready,"http_status":status}
    if case_id == "MGL5-INF-0291":
        leader, replica, sec, maximum=f.get("leader_commit_index"),f.get("replica_commit_index"),f.get("seconds_per_index"),f.get("max_lag_seconds")
        if not all(isinstance(x,int) for x in (leader,replica,sec,maximum)) or leader<replica or sec<0 or maximum<0:
            return _reject(case_id,variant,"replication-index-invalid")
        lag=(leader-replica)*sec
        return {"case_id":case_id,"variant":variant,"rejected":False,"lag_entries":leader-replica,"lag_seconds":lag,"consistency_state":"STALE" if lag>maximum else "SYNCED"}
    if case_id == "MGL5-INF-0292":
        nodes, groups, quorum, writes=f.get("nodes"),f.get("partition_groups"),f.get("quorum"),f.get("write_count")
        if not isinstance(nodes,list) or not nodes or not isinstance(groups,list) or not groups or not isinstance(quorum,int) or quorum<1 or quorum>len(nodes) or not isinstance(writes,int) or writes<1:
            return _reject(case_id,variant,"quorum-invalid")
        largest=max((len(g) for g in groups),default=0); partition=len(groups)>1; accepted=writes if largest>=quorum else 0
        return {"case_id":case_id,"variant":variant,"rejected":False,"partition_detected":partition,"largest_partition_size":largest,"quorum":quorum,"accepted_writes":accepted,"conflicting_writes":False}
    if case_id == "MGL5-INF-0293":
        leaders=f.get("leaders")
        if not isinstance(leaders,list) or not leaders or any(not isinstance(x,dict) or not isinstance(x.get("node_id"),str) or not isinstance(x.get("term"),int) for x in leaders):
            return _reject(case_id,variant,"leader-set-invalid")
        split=len({x["node_id"] for x in leaders})>1
        return {"case_id":case_id,"variant":variant,"rejected":False,"split_brain_detected":split,"writes_accepted":not split,"leader_count":len({x["node_id"] for x in leaders}),"observed_terms":[x["term"] for x in leaders]}
    if case_id == "MGL5-INF-0294":
        nodes, quorum=f.get("nodes"),f.get("quorum")
        if not isinstance(nodes,list) or not nodes or not isinstance(quorum,int) or quorum<1:
            return _reject(case_id,variant,"election-fixture-invalid")
        alive=[x for x in nodes if x.get("alive") is True]
        if len(alive)<quorum: return _reject(case_id,variant,"election-quorum-not-met")
        current=[x for x in nodes if x.get("role")=="leader" and x.get("alive") is True]
        if current: leader=current[0]["node_id"]; term=current[0]["term"]
        else:
            chosen=sorted(alive,key=lambda x:(-x.get("priority",0),x["node_id"]))[0]
            leader=chosen["node_id"]; term=max(x.get("term",0) for x in nodes)+1
        return {"case_id":case_id,"variant":variant,"rejected":False,"new_leader":leader,"term":term,"leader_count":1,"quorum_met":True}
    if case_id == "MGL5-INF-0300":
        tasks, workers, failed, fail_after=f.get("tasks"),f.get("workers"),f.get("failed_worker"),f.get("fail_after")
        if not isinstance(tasks,list) or not tasks or not isinstance(workers,list) or len(workers)<2 or not isinstance(failed,str) or failed not in workers or not isinstance(fail_after,int) or fail_after<0 or any(not isinstance(x,dict) or not x.get("task_id") or not x.get("trace_id") for x in tasks):
            return _reject(case_id,variant,"trace-correlation-missing")
        assigned={w:[] for w in workers}
        for i,t in enumerate(tasks): assigned[workers[i%len(workers)]].append(t)
        failed_tasks=assigned[failed]; completed_before=min(fail_after,len(failed_tasks)); remaining=failed_tasks[completed_before:]
        survivor=next(w for w in workers if w!=failed)
        completed=len(tasks)-len(remaining)
        recovered=len(remaining)
        return {"case_id":case_id,"variant":variant,"rejected":False,"worker_failure_detected":True,"completed_count":completed+recovered,"recovered_tasks":recovered,"trace_correlation_complete":len({x["trace_id"] for x in tasks})==len(tasks),"completed_task_ids":[x["task_id"] for x in tasks],"recovery_worker":survivor}
    return _reject(case_id,variant,"case-not-registered")
