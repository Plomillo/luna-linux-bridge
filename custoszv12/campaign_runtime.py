"""CUSTOSZ V12: durable campaign control added over the certified V11 store."""
from __future__ import annotations
import hashlib, json, re, sqlite3, uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable
from custoszv11.crfu.durable_store import DurableMissionStore, DurableStoreError, canonical

SCHEMA_VERSION = "1.1"
N_CONDITIONS = 26
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

def sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def now() -> str: return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
def require_sha(value: str, field: str) -> str:
    if not isinstance(value,str) or not SHA256_RE.fullmatch(value): raise ValueError(f"{field}_MUST_BE_SHA256")
    return value

@dataclass(frozen=True)
class ConditionDefinition:
    condition_id: str
    ordinal: int
    title: str
    section_text: str
    section_sha256: str
    acceptance_sha256: str
    dependencies: tuple[str,...]

@dataclass(frozen=True)
class TrainingCaseDefinition:
    case_id: str
    title: str
    domain_id: str
    domain_title: str
    source_operation: str
    fixture_id: str
    seed: str
    fixture_spec: str
    pass_criterion: str
    oracle_spec: str
    section_text: str
    section_sha256: str

@dataclass(frozen=True)
class TheoreticalCaseDefinition:
    case_id: str
    section_text: str
    section_sha256: str

class ConditionRegistry:
    """Parses and hash-binds the 26 conditions, 1000 INF cases and 50 TEO cases."""
    def __init__(self, definitions: Iterable[ConditionDefinition], contract_sha256: str, adapters=None,
                 training_cases: Iterable[TrainingCaseDefinition]=(), training_program_sha256=None,
                 theoretical_cases: Iterable[TheoreticalCaseDefinition]=()):
        self.contract_sha256=require_sha(contract_sha256,"CONTRACT_SHA256")
        self.items=tuple(definitions)
        expected=tuple(f"C{i:02d}" for i in range(1,N_CONDITIONS+1))
        if tuple(x.condition_id for x in self.items)!=expected: raise ValueError("REGISTRY_MUST_BE_EXACT_C01_C26")
        for i,x in enumerate(self.items):
            deps=() if i==0 else (expected[i-1],)
            if x.ordinal!=i+1 or x.dependencies!=deps or not x.title or not x.section_text:
                raise ValueError("CONDITION_ID_ORDER_DEPENDENCY_OR_SOURCE_INVALID")
            require_sha(x.section_sha256,"SECTION_SHA256"); require_sha(x.acceptance_sha256,"ACCEPTANCE_SHA256")
        self.by_id={x.condition_id:x for x in self.items}
        self.training_cases=tuple(training_cases)
        self.training_by_id={x.case_id:x for x in self.training_cases}
        self.training_program_sha256=require_sha(training_program_sha256,"TRAINING_PROGRAM_SHA256") if training_program_sha256 else None
        self.theoretical_cases=tuple(theoretical_cases)
        self.theoretical_by_id={x.case_id:x for x in self.theoretical_cases}
        if self.training_cases:
            expected_cases=tuple(f"MGL5-INF-{i:04d}" for i in range(1,1001))
            if tuple(x.case_id for x in self.training_cases)!=expected_cases:
                raise ValueError("TRAINING_CASE_REGISTRY_MUST_BE_EXACT_1000_ID_RANGE")
            domains={}
            for case in self.training_cases:
                if not all((case.title,case.domain_id,case.domain_title,case.source_operation,case.fixture_id,case.seed,case.fixture_spec,case.pass_criterion,case.oracle_spec,case.section_text)):
                    raise ValueError("TRAINING_CASE_SOURCE_FIELD_MISSING:"+case.case_id)
                require_sha(case.section_sha256,"TRAINING_CASE_SECTION_SHA256")
                domains[case.domain_id]=domains.get(case.domain_id,0)+1
            if set(domains)!={f"D{i:02d}" for i in range(1,21)} or any(n!=50 for n in domains.values()):
                raise ValueError("TRAINING_CORPUS_MUST_BE_20_DOMAINS_X_50_CASES")
            expected_teo=tuple(f"MGL5-TEO-{i:04d}" for i in range(1,51))
            if tuple(x.case_id for x in self.theoretical_cases)!=expected_teo:
                raise ValueError("THEORETICAL_CASE_REGISTRY_MUST_BE_EXACT_50_ID_RANGE")
            for case in self.theoretical_cases: require_sha(case.section_sha256,"THEORETICAL_CASE_SECTION_SHA256")
        self.adapters={}
        for cid,binding in (adapters or {}).items():
            self.bind_adapter(cid,binding["executor_key"],binding["validator_key"])
    def bind_adapter(self,condition_id,executor_key,validator_key):
        self.get(condition_id)
        if not isinstance(executor_key,str) or not executor_key.strip() or not isinstance(validator_key,str) or not validator_key.strip() or executor_key==validator_key:
            raise ValueError("CONDITION_EXECUTOR_AND_DISTINCT_VALIDATOR_REQUIRED")
        binding={"executor_key":executor_key,"validator_key":validator_key}
        old=self.adapters.get(condition_id)
        if old is not None and old!=binding:
            raise ValueError("CONDITION_ADAPTER_REASSIGNMENT_FORBIDDEN")
        self.adapters[condition_id]=binding
        return dict(binding)
    def adapter_binding(self,condition_id):
        self.get(condition_id)
        return dict(self.adapters[condition_id]) if condition_id in self.adapters else None
    def require_adapter(self,condition_id):
        binding=self.adapter_binding(condition_id)
        if binding is None:
            raise DurableStoreError("CONDITION_EXECUTOR_OR_VALIDATOR_NOT_REGISTERED")
        return binding
    def require_complete_adapters(self):
        missing=[x.condition_id for x in self.items if x.condition_id not in self.adapters]
        if missing: raise DurableStoreError("CONDITION_ADAPTER_REGISTRY_INCOMPLETE:"+",".join(missing))
        return {k:dict(v) for k,v in self.adapters.items()}
    @staticmethod
    def _extract_acceptance(condition_id,section):
        checkpoint=re.search(r"(?m)^\*\*Checkpoint obligatorio:\*\*\s*CP-(C\d{2})\.?\s*$",section)
        if not checkpoint or checkpoint.group(1)!=condition_id:
            raise ValueError("CONDITION_CHECKPOINT_MISSING_OR_MISMATCHED:"+condition_id)
        marker=re.search(r"(?ms)^\*\*Aceptación:\*\*\s*(.*?)(?=^\*\*Checkpoint obligatorio:\*\*|^##\s+C\d{2}\b|\Z)",section)
        acceptance=marker.group(1).strip() if marker else ""
        if not acceptance and condition_id=="C26":
            terminal=re.search(r"(?m)^###\s+Condición final\s*$",section)
            if terminal: acceptance=section[terminal.end():checkpoint.start()].strip()
        if not acceptance or not re.search(r"\S",acceptance):
            raise ValueError("CONDITION_ACCEPTANCE_CRITERION_MISSING:"+condition_id)
        return acceptance
    @staticmethod
    def parse_training_program(text,training_program_sha256):
        if sha(text.encode("utf-8"))!=training_program_sha256:
            raise ValueError("TRAINING_PROGRAM_CONTENT_SHA256_MISMATCH")
        matches=list(re.finditer(r"(?m)^\[(MGL5-INF-\d{4})\]\s*(.+?)\s*$",text))
        expected=tuple(f"MGL5-INF-{i:04d}" for i in range(1,1001))
        if tuple(m.group(1) for m in matches)!=expected:
            raise ValueError("TRAINING_PROGRAM_CASE_IDS_NOT_EXACT_1000")
        cases=[]
        for i,m in enumerate(matches):
            end=matches[i+1].start() if i+1<len(matches) else len(text)
            if i==len(matches)-1:
                teo_start=re.search(r"(?m)^\[MGL5-TEO-\d{4}\]",text[m.end():])
                if teo_start: end=m.end()+teo_start.start()
            section=text[m.start():end].strip()
            header=m.group(2).strip()
            hm=re.fullmatch(r"(.+?)\s*\|\s*(D\d{2})\s+(.+)",header)
            source=re.search(r"(?m)^FUENTE/OPERACIÓN:\s*(.+)$",section)
            fixture=re.search(r"(?m)^FIXTURE\+EJECUCIÓN:\s*(.+)$",section)
            criterion=re.search(r"(?m)^PASS:\s*(.+)$",section)
            oracle=re.search(r"(?m)^ORÁCULO:\s*(.+)$",section)
            if not all((hm,source,fixture,criterion,oracle)):
                raise ValueError("TRAINING_CASE_REQUIRED_FIELD_MISSING:"+m.group(1))
            fm=re.match(r"(FX-MGL5-INF-\d{4});\s*seed=(\d{4});",fixture.group(1))
            suffix=m.group(1)[-4:]
            if not fm or fm.group(1)!="FX-"+m.group(1) or fm.group(2)!=suffix:
                raise ValueError("TRAINING_CASE_FIXTURE_OR_SEED_MISMATCH:"+m.group(1))
            if "negativo/borde" not in fixture.group(1) or "repetir 3 veces" not in fixture.group(1):
                raise ValueError("TRAINING_CASE_CONTROL_OR_REPETITION_POLICY_MISSING:"+m.group(1))
            if "ESTADO=NOT_RUN" not in oracle.group(1):
                raise ValueError("TRAINING_CASE_INITIAL_STATE_NOT_NOT_RUN:"+m.group(1))
            cases.append(TrainingCaseDefinition(m.group(1),hm.group(1).strip(),hm.group(2),hm.group(3).strip(),
                source.group(1).strip(),fm.group(1),fm.group(2),fixture.group(1).strip(),
                criterion.group(1).strip(),oracle.group(1).strip(),section,sha(section.encode("utf-8"))))
        teo_matches=list(re.finditer(r"(?m)^\[(MGL5-TEO-\d{4})\].*$",text))
        expected_teo=tuple(f"MGL5-TEO-{i:04d}" for i in range(1,51))
        if tuple(m.group(1) for m in teo_matches)!=expected_teo:
            raise ValueError("TRAINING_PROGRAM_TEO_IDS_NOT_EXACT_50")
        theoretical=[]
        for i,m in enumerate(teo_matches):
            end=teo_matches[i+1].start() if i+1<len(teo_matches) else (re.search(r"(?m)^PARTE III",text[m.end():]).start()+m.end() if re.search(r"(?m)^PARTE III",text[m.end():]) else len(text))
            section=text[m.start():end].strip()
            if "OPERACIÓN:" not in section or "CRITERIO:" not in section or "CONTROL:" not in section:
                raise ValueError("THEORETICAL_CASE_REQUIRED_FIELD_MISSING:"+m.group(1))
            theoretical.append(TheoreticalCaseDefinition(m.group(1),section,sha(section.encode("utf-8"))))
        footer=re.search(r"(?m)^INTEGRIDAD:\s*(.+)$",text)
        if not footer or not all(x in footer.group(1) for x in ("INF_UNIQUE=1000","DOMAINS=20","PER_DOMAIN=50","TEO_UNIQUE=50","INITIAL_STATUS=NOT_RUN","CERTIFICATION=NOT_CLAIMED")):
            raise ValueError("TRAINING_PROGRAM_INTEGRITY_FOOTER_INVALID")
        return tuple(cases),tuple(theoretical)
    def require_complete_training_cases(self):
        if len(self.training_cases)!=1000 or not self.training_program_sha256:
            raise DurableStoreError("EXACT_TRAINING_PROGRAM_AND_1000_CASE_REGISTRY_REQUIRED")
        return self.training_by_id
    @classmethod
    def from_contract(cls, text: str, contract_sha256: str, adapters=None, *, training_program_text=None, training_program_sha256=None):
        if sha(text.encode("utf-8")) != contract_sha256:
            raise ValueError("CONTRACT_CONTENT_SHA256_MISMATCH")
        matches=list(re.finditer(r"(?m)^##\s+(C\d{2})\s*[—-]\s*(.+?)\s*$",text))
        items=[]
        for i,m in enumerate(matches):
            section=text[m.start():matches[i+1].start() if i+1<len(matches) else len(text)].strip()
            acceptance=cls._extract_acceptance(m.group(1),section)
            n=int(m.group(1)[1:]); deps=() if n==1 else (f"C{n-1:02d}",)
            items.append(ConditionDefinition(m.group(1),n,m.group(2).strip(),section,
                sha(section.encode()),sha(acceptance.encode()),deps))
        if len(items)!=N_CONDITIONS: raise ValueError(f"EXPECTED_26_CONDITIONS_FOUND_{len(items)}")
        cases=()
        if training_program_text is not None:
            if not training_program_sha256: raise ValueError("TRAINING_PROGRAM_SHA256_REQUIRED")
            cases,theoretical=cls.parse_training_program(training_program_text,training_program_sha256)
        else: theoretical=()
        return cls(items,contract_sha256,adapters,cases,training_program_sha256,theoretical)
    def get(self,condition_id): 
        if condition_id not in self.by_id: raise KeyError("UNKNOWN_CONDITION")
        return self.by_id[condition_id]

class CheckpointSchema:
    REQUIRED={"schema_version","campaign_id","condition_id","task_id","attempt_id","plan_id","plan_version",
      "commit_sha","branch","source_hashes","execution_state","last_result","remote_operation",
      "workflow_run_id","artifacts","evidence","next_operation"}
    @classmethod
    def validate(cls,p):
        if not isinstance(p,dict) or cls.REQUIRED-set(p): raise ValueError("CHECKPOINT_REQUIRED_FIELDS_MISSING")
        if p["schema_version"]!=SCHEMA_VERSION: raise ValueError("CHECKPOINT_SCHEMA_VERSION_UNSUPPORTED")
        for k in ("campaign_id","condition_id","task_id","plan_id","plan_version","branch","execution_state","next_operation"):
            if not isinstance(p[k],str) or not p[k].strip(): raise ValueError(f"CHECKPOINT_{k.upper()}_REQUIRED")
        if not re.fullmatch(r"C\d{2}",p["condition_id"]): raise ValueError("CHECKPOINT_CONDITION_INVALID")
        if p["attempt_id"] is not None and not isinstance(p["attempt_id"],str): raise ValueError("CHECKPOINT_ATTEMPT_INVALID")
        if p["commit_sha"] is not None and not re.fullmatch(r"[0-9a-f]{40}",p["commit_sha"]): raise ValueError("CHECKPOINT_COMMIT_INVALID")
        if not isinstance(p["source_hashes"],dict) or not isinstance(p["artifacts"],list) or not isinstance(p["evidence"],list):
            raise ValueError("CHECKPOINT_COLLECTION_TYPES_INVALID")
        for k,v in p["source_hashes"].items(): require_sha(v,f"SOURCE_{k}")
        for e in p["evidence"]:
            if not isinstance(e,dict): raise ValueError("EVIDENCE_ENTRY_INVALID")
            require_sha(e.get("sha256"),"EVIDENCE_SHA256")
        return p
    @classmethod
    def encode(cls,p): cls.validate(p); return canonical(p).encode()
    @classmethod
    def decode(cls,b):
        try: return cls.validate(json.loads(b.decode("utf-8")))
        except (UnicodeDecodeError,json.JSONDecodeError) as e: raise ValueError("CHECKPOINT_JSON_INVALID") from e

class CampaignController:
    STATES={"NOT_STARTED","IN_PROGRESS","BLOCKED","FAILED","AWAITING_VALIDATION","PASS","REOPENED"}
    def __init__(self,store:DurableMissionStore,campaign_id:str,mission_id:str,owner_id:str,fencing_token:int,registry:ConditionRegistry):
        self.store,self.campaign_id,self.mission_id=store,campaign_id,mission_id
        self.owner_id,self.fencing_token,self.registry=owner_id,fencing_token,registry
        self._schema()
    @classmethod
    def bootstrap(cls,store,campaign_id,mission_id,owner_id,registry,*,program_sha256,lease_seconds=3600):
        require_sha(program_sha256,"TRAINING_PROGRAM_SHA256")
        registry.require_complete_adapters()
        registry.require_complete_training_cases()
        if registry.training_program_sha256!=program_sha256:
            raise DurableStoreError("TRAINING_PROGRAM_IDENTITY_MISMATCH")
        store.submit(mission_id,{"runtime":"CUSTOSZV12","campaign_id":campaign_id,
          "contract_sha256":registry.contract_sha256,"program_sha256":program_sha256})
        lease=store.claim_lease(mission_id,owner_id,lease_seconds)
        if not lease: raise DurableStoreError("CAMPAIGN_LEASE_UNAVAILABLE")
        return cls(store,campaign_id,mission_id,owner_id,lease["fencing_token"],registry)
    def _schema(self):
        db=self.store._connect()
        try:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS v12_campaigns(campaign_id TEXT PRIMARY KEY,mission_id TEXT NOT NULL UNIQUE REFERENCES v11_missions(mission_id),contract_sha256 TEXT NOT NULL,program_sha256 TEXT NOT NULL,state TEXT NOT NULL,counter INTEGER NOT NULL,version INTEGER NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS v12_cases(campaign_id TEXT NOT NULL REFERENCES v12_campaigns(campaign_id),condition_id TEXT NOT NULL,case_id TEXT NOT NULL,domain_id TEXT NOT NULL,domain_title TEXT NOT NULL,title TEXT NOT NULL,source_operation TEXT NOT NULL,fixture_spec TEXT NOT NULL,pass_criterion TEXT NOT NULL,oracle_spec TEXT NOT NULL,section_sha256 TEXT NOT NULL,initial_state TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(campaign_id,case_id));
            CREATE TABLE IF NOT EXISTS v12_theoretical_cases(campaign_id TEXT NOT NULL REFERENCES v12_campaigns(campaign_id),case_id TEXT NOT NULL,section_text TEXT NOT NULL,section_sha256 TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(campaign_id,case_id));
            CREATE TABLE IF NOT EXISTS v12_conditions(campaign_id TEXT NOT NULL REFERENCES v12_campaigns(campaign_id),condition_id TEXT NOT NULL,ordinal INTEGER NOT NULL,title TEXT NOT NULL,section_sha256 TEXT NOT NULL,acceptance_sha256 TEXT NOT NULL,dependencies_json TEXT NOT NULL,state TEXT NOT NULL,latest_checkpoint_sha256 TEXT,updated_at TEXT NOT NULL,executor_key TEXT,validator_key TEXT,PRIMARY KEY(campaign_id,condition_id),UNIQUE(campaign_id,ordinal));
            CREATE TABLE IF NOT EXISTS v12_attempts(attempt_id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,condition_id TEXT NOT NULL,case_id TEXT NOT NULL,attempt_no INTEGER NOT NULL,state TEXT NOT NULL,executor_id TEXT NOT NULL,input_sha256 TEXT NOT NULL,result_sha256 TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,execution_kind TEXT NOT NULL,repetition_index INTEGER,oracle_sha256 TEXT,supersedes_attempt_id TEXT REFERENCES v12_attempts(attempt_id),case_manifest_json TEXT,case_manifest_sha256 TEXT,result_manifest_json TEXT,result_manifest_sha256 TEXT,UNIQUE(campaign_id,condition_id,case_id,attempt_no));
            CREATE TABLE IF NOT EXISTS v12_tasks(task_id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,plan_id TEXT NOT NULL,plan_sha256 TEXT NOT NULL,intensity TEXT NOT NULL,state TEXT NOT NULL,approved_by TEXT,approval_sha256 TEXT,slot INTEGER,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS v12_task_slot_unique ON v12_tasks(slot) WHERE slot IS NOT NULL;
            CREATE TABLE IF NOT EXISTS v12_failures(failure_id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,condition_id TEXT NOT NULL,attempt_id TEXT,classification TEXT NOT NULL,evidence_sha256 TEXT NOT NULL,root_cause TEXT,state TEXT NOT NULL,created_at TEXT NOT NULL,closure_attempt_id TEXT,closure_validation_sha256 TEXT,closed_at TEXT);
            CREATE TABLE IF NOT EXISTS v12_repairs(repair_id TEXT PRIMARY KEY,failure_id TEXT NOT NULL REFERENCES v12_failures(failure_id),diff_sha256 TEXT NOT NULL,commit_sha TEXT NOT NULL,test_report_sha256 TEXT NOT NULL,validator_id TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS v12_validations(validation_id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,condition_id TEXT NOT NULL,executor_id TEXT NOT NULL,validator_id TEXT NOT NULL,receipt_sha256 TEXT NOT NULL,evidence_sha256 TEXT NOT NULL,acceptance_sha256 TEXT NOT NULL,verdict TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS v12_checkpoints(campaign_id TEXT NOT NULL,condition_id TEXT NOT NULL,sequence INTEGER NOT NULL,schema_version TEXT NOT NULL,payload BLOB NOT NULL,payload_sha256 TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(campaign_id,condition_id,sequence));
            """)
            campaign_columns={r["name"] for r in db.execute("PRAGMA table_info(v12_campaigns)")}
            if "program_sha256" not in campaign_columns:
                db.execute("ALTER TABLE v12_campaigns ADD COLUMN program_sha256 TEXT")
            condition_columns={r["name"] for r in db.execute("PRAGMA table_info(v12_conditions)")}
            for column in ("executor_key","validator_key"):
                if column not in condition_columns:
                    db.execute(f"ALTER TABLE v12_conditions ADD COLUMN {column} TEXT")
            failure_columns={r["name"] for r in db.execute("PRAGMA table_info(v12_failures)")}
            for column in ("closure_attempt_id","closure_validation_sha256","closed_at"):
                if column not in failure_columns:
                    db.execute(f"ALTER TABLE v12_failures ADD COLUMN {column} TEXT")
            attempt_columns={r["name"] for r in db.execute("PRAGMA table_info(v12_attempts)")}
            for column,definition in (("execution_kind","TEXT NOT NULL DEFAULT 'STANDARD'"),("repetition_index","INTEGER"),("oracle_sha256","TEXT"),("supersedes_attempt_id","TEXT"),("case_manifest_json","TEXT"),("case_manifest_sha256","TEXT"),("result_manifest_json","TEXT"),("result_manifest_sha256","TEXT")):
                if column not in attempt_columns:
                    db.execute(f"ALTER TABLE v12_attempts ADD COLUMN {column} {definition}")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS v12_attempt_supersedes_unique ON v12_attempts(supersedes_attempt_id) WHERE supersedes_attempt_id IS NOT NULL")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS v12_c05_root_repetition_unique ON v12_attempts(campaign_id,condition_id,case_id,repetition_index) WHERE condition_id='C05' AND execution_kind='NORMAL_REPETITION'")
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM v12_campaigns WHERE campaign_id=?",(self.campaign_id,)).fetchone()
            if row:
                if row["mission_id"]!=self.mission_id or row["contract_sha256"]!=self.registry.contract_sha256 or row["program_sha256"]!=self.registry.training_program_sha256: raise DurableStoreError("CAMPAIGN_IDENTITY_CONFLICT")
                n=db.execute("SELECT COUNT(*) n FROM v12_conditions WHERE campaign_id=?",(self.campaign_id,)).fetchone()["n"]
                if n!=26: raise DurableStoreError("CAMPAIGN_REGISTRY_INCOMPLETE")
                case_n=db.execute("SELECT COUNT(*) n FROM v12_cases WHERE campaign_id=? AND condition_id='C05'",(self.campaign_id,)).fetchone()["n"]
                teo_n=db.execute("SELECT COUNT(*) n FROM v12_theoretical_cases WHERE campaign_id=?",(self.campaign_id,)).fetchone()["n"]
                if case_n!=1000 or teo_n!=50: raise DurableStoreError("TRAINING_CASE_REGISTRY_INCOMPLETE")
                for case in self.registry.training_cases:
                    saved_case=db.execute("SELECT section_sha256,fixture_spec,pass_criterion,oracle_spec FROM v12_cases WHERE campaign_id=? AND case_id=?",(self.campaign_id,case.case_id)).fetchone()
                    if not saved_case or saved_case["section_sha256"]!=case.section_sha256 or saved_case["fixture_spec"]!=case.fixture_spec or saved_case["pass_criterion"]!=case.pass_criterion or saved_case["oracle_spec"]!=case.oracle_spec:
                        raise DurableStoreError("C05_CASE_SOURCE_DRIFT")
                for case in self.registry.theoretical_cases:
                    saved_teo=db.execute("SELECT section_sha256 FROM v12_theoretical_cases WHERE campaign_id=? AND case_id=?",(self.campaign_id,case.case_id)).fetchone()
                    if not saved_teo or saved_teo["section_sha256"]!=case.section_sha256:
                        raise DurableStoreError("TEO_CASE_SOURCE_DRIFT")
                for item in self.registry.items:
                    saved=db.execute("SELECT section_sha256,acceptance_sha256,ordinal,executor_key,validator_key FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,item.condition_id)).fetchone()
                    binding=self.registry.adapter_binding(item.condition_id)
                    if not saved or saved["section_sha256"]!=item.section_sha256 or saved["acceptance_sha256"]!=item.acceptance_sha256 or saved["ordinal"]!=item.ordinal or saved["executor_key"]!=(binding or {}).get("executor_key") or saved["validator_key"]!=(binding or {}).get("validator_key"):
                        raise DurableStoreError("CAMPAIGN_REGISTRY_SOURCE_OR_ADAPTER_DRIFT")
                db.commit(); return
            self.store._assert_fence(db,self.mission_id,self.owner_id,self.fencing_token)
            t=now()
            db.execute("INSERT INTO v12_campaigns(campaign_id,mission_id,contract_sha256,program_sha256,state,counter,version,created_at,updated_at) VALUES(?,?,?,?,'ACTIVE',0,1,?,?)",(self.campaign_id,self.mission_id,self.registry.contract_sha256,self.registry.training_program_sha256,t,t))
            for x in self.registry.items:
                binding=self.registry.adapter_binding(x.condition_id) or {}
                db.execute("INSERT INTO v12_conditions(campaign_id,condition_id,ordinal,title,section_sha256,acceptance_sha256,dependencies_json,state,latest_checkpoint_sha256,updated_at,executor_key,validator_key) VALUES(?,?,?,?,?,?,?,'NOT_STARTED',NULL,?,?,?)",
                  (self.campaign_id,x.condition_id,x.ordinal,x.title,x.section_sha256,x.acceptance_sha256,canonical(list(x.dependencies)),t,binding.get("executor_key"),binding.get("validator_key")))
            for case in self.registry.training_cases:
                db.execute("INSERT INTO v12_cases(campaign_id,condition_id,case_id,domain_id,domain_title,title,source_operation,fixture_spec,pass_criterion,oracle_spec,section_sha256,initial_state,state,created_at,updated_at) VALUES(?,'C05',?,?,?,?,?,?,?,?,?,'NOT_RUN','NOT_RUN',?,?)",
                    (self.campaign_id,case.case_id,case.domain_id,case.domain_title,case.title,case.source_operation,case.fixture_spec,case.pass_criterion,case.oracle_spec,case.section_sha256,t,t))
            for case in self.registry.theoretical_cases:
                db.execute("INSERT INTO v12_theoretical_cases(campaign_id,case_id,section_text,section_sha256,state,created_at,updated_at) VALUES(?,?,?,?, 'NOT_RUN',?,?)",
                    (self.campaign_id,case.case_id,case.section_text,case.section_sha256,t,t))
            self.store._insert_event(db,self.mission_id,"V12_CAMPAIGN_CREATED",None,"ACTIVE",{"campaign_id":self.campaign_id,"contract_sha256":self.registry.contract_sha256,"program_sha256":self.registry.training_program_sha256,"condition_count":26,"c05_case_count":1000,"theoretical_case_count":50,"adapter_bindings":self.registry.require_complete_adapters()})
            db.commit()
        except Exception:
            if db.in_transaction: db.rollback()
            raise
        finally: db.close()
    def _tx(self):
        db=self.store._connect(); db.execute("BEGIN IMMEDIATE")
        self.store._assert_fence(db,self.mission_id,self.owner_id,self.fencing_token)
        return db
    @staticmethod
    def _counter(db,campaign_id):
        rows=db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? ORDER BY ordinal",(campaign_id,)).fetchall()
        n=0
        for r in rows:
            if r["state"]!="PASS": break
            n+=1
        return n
    def status(self):
        with self.store._connect() as db:
            c=dict(db.execute("SELECT * FROM v12_campaigns WHERE campaign_id=?",(self.campaign_id,)).fetchone())
            c["conditions"]=[dict(x) for x in db.execute("SELECT * FROM v12_conditions WHERE campaign_id=? ORDER BY ordinal",(self.campaign_id,))]
            c["counter"]=self._counter(db,self.campaign_id)
            return c
    def begin_condition(self,cid):
        x=self.registry.get(cid); binding=self.registry.require_adapter(cid); db=self._tx()
        try:
            r=db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,cid)).fetchone()
            if not r or r["state"] not in {"NOT_STARTED","REOPENED","BLOCKED","FAILED"}: raise DurableStoreError("CONDITION_TRANSITION_INVALID")
            if x.dependencies and db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,x.dependencies[0])).fetchone()["state"]!="PASS": raise DurableStoreError("DEPENDENCY_NOT_PASS")
            db.execute("UPDATE v12_conditions SET state='IN_PROGRESS',updated_at=? WHERE campaign_id=? AND condition_id=?",(now(),self.campaign_id,cid))
            n=self._counter(db,self.campaign_id); db.execute("UPDATE v12_campaigns SET counter=?,version=version+1,updated_at=? WHERE campaign_id=?",(n,now(),self.campaign_id))
            self.store._insert_event(db,self.mission_id,"V12_CONDITION_STARTED",r["state"],"IN_PROGRESS",{"condition_id":cid,"ordinal":x.ordinal,"executor_key":binding["executor_key"],"validator_key":binding["validator_key"]})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    def set_state(self,cid,state,reason):
        if state not in {"BLOCKED","FAILED","AWAITING_VALIDATION"} or not reason: raise ValueError("STATE_AND_REASON_REQUIRED")
        db=self._tx()
        try:
            r=db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,cid)).fetchone()
            if not r or r["state"] not in {"IN_PROGRESS","AWAITING_VALIDATION","BLOCKED","FAILED"}: raise DurableStoreError("CONDITION_TRANSITION_INVALID")
            db.execute("UPDATE v12_conditions SET state=?,updated_at=? WHERE campaign_id=? AND condition_id=?",(state,now(),self.campaign_id,cid))
            n=self._counter(db,self.campaign_id); db.execute("UPDATE v12_campaigns SET counter=?,version=version+1,updated_at=? WHERE campaign_id=?",(n,now(),self.campaign_id))
            self.store._insert_event(db,self.mission_id,"V12_CONDITION_STATE_CHANGED",r["state"],state,{"condition_id":cid,"reason":reason})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    def checkpoint(self,cid,sequence,payload):
        self.registry.get(cid)
        if payload.get("campaign_id")!=self.campaign_id or payload.get("condition_id")!=cid: raise ValueError("CHECKPOINT_SCOPE_MISMATCH")
        raw=CheckpointSchema.encode(payload); h=sha(raw); db=self._tx()
        try:
            condition=db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,cid)).fetchone()
            if not condition or condition["state"] not in {"IN_PROGRESS","AWAITING_VALIDATION","BLOCKED","FAILED"}:
                raise DurableStoreError("CHECKPOINT_CONDITION_NOT_ACTIVE_OR_RECOVERABLE")
            prior=db.execute("SELECT MAX(sequence) n FROM v12_checkpoints WHERE campaign_id=? AND condition_id=?",(self.campaign_id,cid)).fetchone()["n"]
            if isinstance(sequence,bool) or sequence<1 or (prior is not None and sequence<=prior): raise DurableStoreError("CHECKPOINT_SEQUENCE_NOT_MONOTONIC")
            db.execute("INSERT INTO v12_checkpoints VALUES(?,?,?,?,?,?,?)",(self.campaign_id,cid,sequence,SCHEMA_VERSION,raw,h,now()))
            db.execute("UPDATE v12_conditions SET latest_checkpoint_sha256=?,updated_at=? WHERE campaign_id=? AND condition_id=?",(h,now(),self.campaign_id,cid))
            event_id=self.store._insert_event(db,self.mission_id,"V12_SEMANTIC_CHECKPOINT",None,"CHECKPOINTED",{"condition_id":cid,"sequence":sequence,"sha256":h})
            global_seq=db.execute("SELECT MAX(sequence) n FROM v11_checkpoints WHERE mission_id=?",(self.mission_id,)).fetchone()["n"]
            global_seq=1 if global_seq is None else int(global_seq)+1
            db.execute("INSERT INTO v11_checkpoints VALUES(?,?,?,?,?,?)",(self.mission_id,global_seq,raw,h,event_id,now()))
            db.commit(); return h
        except Exception: db.rollback(); raise
        finally: db.close()
    def reopen(self,cid,reason):
        x=self.registry.get(cid)
        if not reason: raise ValueError("REOPEN_REASON_REQUIRED")
        db=self._tx()
        try:
            rows=db.execute("SELECT condition_id,state FROM v12_conditions WHERE campaign_id=? AND ordinal>=? ORDER BY ordinal",(self.campaign_id,x.ordinal)).fetchall()
            for r in rows:
                if r["state"] in {"PASS","IN_PROGRESS","AWAITING_VALIDATION","BLOCKED","FAILED"}:
                    db.execute("UPDATE v12_conditions SET state='REOPENED',updated_at=? WHERE campaign_id=? AND condition_id=?",(now(),self.campaign_id,r["condition_id"]))
                    self.store._insert_event(db,self.mission_id,"V12_CONDITION_REOPENED",r["state"],"REOPENED",{"condition_id":r["condition_id"],"trigger":cid,"reason":reason})
            n=self._counter(db,self.campaign_id); db.execute("UPDATE v12_campaigns SET counter=?,version=version+1,updated_at=? WHERE campaign_id=?",(n,now(),self.campaign_id))
            db.commit(); return n
        except Exception: db.rollback(); raise
        finally: db.close()
    def _accept(self,cid,r):
        integrity=self.store.verify_integrity()
        if integrity.get("status")!="PASS": raise DurableStoreError("ACCEPTANCE_V11_EVENT_OR_OUTBOX_INTEGRITY_FAILED")
        x=self.registry.get(cid)
        if r.get("verdict")!="PASS" or r.get("acceptance_sha256")!=x.acceptance_sha256 or r.get("contract_section_sha256")!=x.section_sha256: raise DurableStoreError("ACCEPTANCE_CRITERIA_HASH_OR_VERDICT_MISMATCH")
        criteria=r.get("criteria_results")
        if r.get("criteria_coverage_complete") is not True or not isinstance(criteria,list) or not criteria:
            raise DurableStoreError("ACCEPTANCE_GATE_CRITERIA_COVERAGE_INCOMPLETE")
        ids=[x.get("criterion_id") for x in criteria if isinstance(x,dict)]
        if len(ids)!=len(criteria) or len(set(ids))!=len(ids) or any(not x for x in ids) or any(x.get("verdict")!="PASS" for x in criteria):
            raise DurableStoreError("ACCEPTANCE_GATE_CRITERION_RESULT_NOT_PASS")
        expected_criterion_id="CONTRACT_ACCEPTANCE:"+x.acceptance_sha256
        if ids!=[expected_criterion_id]:
            raise DurableStoreError("ACCEPTANCE_CRITERIA_ID_SET_MISMATCH")
        binding=self.registry.require_adapter(cid)
        if cid=="C05":
            audit=AttemptRegistry(self).audit_c05_population()
            if not audit["execution_complete"]:
                raise DurableStoreError("C05_POPULATION_OR_ATTEMPT_EVIDENCE_INCOMPLETE")
        if cid=="C08":
            audit=AttemptRegistry(self).audit_c08_closure()
            if not audit["closure_complete"]:
                raise DurableStoreError("C08_1000_CASE_CLOSURE_INCOMPLETE")
        if r.get("executor_id")!=binding["executor_key"] or r.get("validator_id")!=binding["validator_key"]:
            raise DurableStoreError("ACCEPTANCE_GATE_ADAPTER_IDENTITY_MISMATCH")
        if r.get("independent_validation") is not True or r.get("executor_id")==r.get("validator_id"): raise DurableStoreError("INDEPENDENT_VALIDATION_REQUIRED")
        require_sha(r.get("evidence_sha256"),"EVIDENCE_SHA256"); require_sha(r.get("receipt_sha256"),"RECEIPT_SHA256")
        db=self._tx()
        try:
            s=db.execute("SELECT state,latest_checkpoint_sha256 FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,cid)).fetchone()
            if not s or s["state"] not in {"IN_PROGRESS","AWAITING_VALIDATION"}: raise DurableStoreError("CONDITION_NOT_AWAITING_ACCEPTANCE")
            if x.dependencies and db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.campaign_id,x.dependencies[0])).fetchone()["state"]!="PASS": raise DurableStoreError("DEPENDENCY_NOT_PASS")
            checkpoint=db.execute("SELECT payload,payload_sha256 FROM v12_checkpoints WHERE campaign_id=? AND condition_id=? ORDER BY sequence DESC LIMIT 1",(self.campaign_id,cid)).fetchone()
            if not checkpoint: raise DurableStoreError("CONDITION_CHECKPOINT_REQUIRED_BEFORE_PASS")
            if checkpoint["payload_sha256"]!=s["latest_checkpoint_sha256"]: raise DurableStoreError("LATEST_CHECKPOINT_POINTER_MISMATCH")
            checkpoint_bytes=bytes(checkpoint["payload"])
            if sha(checkpoint_bytes)!=checkpoint["payload_sha256"]: raise DurableStoreError("CONDITION_CHECKPOINT_DIGEST_MISMATCH")
            checkpoint_data=CheckpointSchema.decode(checkpoint_bytes)
            if checkpoint_data["campaign_id"]!=self.campaign_id or checkpoint_data["condition_id"]!=cid: raise DurableStoreError("CONDITION_CHECKPOINT_SCOPE_MISMATCH")
            db.execute("INSERT INTO v12_validations VALUES(?,?,?,?,?,?,?,?,'PASS',?)",(str(uuid.uuid4()),self.campaign_id,cid,r["executor_id"],r["validator_id"],r["receipt_sha256"],r["evidence_sha256"],x.acceptance_sha256,now()))
            db.execute("UPDATE v12_conditions SET state='PASS',updated_at=? WHERE campaign_id=? AND condition_id=?",(now(),self.campaign_id,cid))
            n=self._counter(db,self.campaign_id); db.execute("UPDATE v12_campaigns SET counter=?,version=version+1,updated_at=? WHERE campaign_id=?",(n,now(),self.campaign_id))
            self.store._insert_event(db,self.mission_id,"V12_CONDITION_ACCEPTED",s["state"],"PASS",{"condition_id":cid,"counter":n,"receipt_sha256":r["receipt_sha256"],"evidence_sha256":r["evidence_sha256"]})
            db.commit(); return n
        except Exception: db.rollback(); raise
        finally: db.close()

class AttemptRegistry:
    def __init__(self,c): self.c=c
    def create(self,cid,case_id,attempt_no,executor_id,input_sha256,*,execution_kind=None,repetition_index=None,supersedes_attempt_id=None):
        self.c.registry.get(cid); binding=self.c.registry.require_adapter(cid); require_sha(input_sha256,"INPUT_SHA256")
        if not case_id or not executor_id or executor_id!=binding["executor_key"] or isinstance(attempt_no,bool) or not isinstance(attempt_no,int) or attempt_no<1: raise ValueError("ATTEMPT_IDENTITY_INVALID_OR_EXECUTOR_MISMATCH")
        db=self.c._tx()
        try:
            if cid=="C05":
                if not re.fullmatch(r"MGL5-INF-\d{4}",case_id) or execution_kind not in {"NORMAL_REPETITION","NEGATIVE_CONTROL","BOUNDARY_CONTROL","REPAIR_RERUN","REEXECUTION"}:
                    raise ValueError("C05_CASE_ID_OR_EXECUTION_KIND_INVALID")
                if execution_kind=="NORMAL_REPETITION" and (isinstance(repetition_index,bool) or repetition_index not in {1,2,3} or attempt_no!=repetition_index or supersedes_attempt_id is not None):
                    raise ValueError("C05_NORMAL_REPETITION_INDEX_MUST_BE_1_TO_3")
                if execution_kind in {"NEGATIVE_CONTROL","BOUNDARY_CONTROL"} and (repetition_index is not None or supersedes_attempt_id is not None):
                    raise ValueError("C05_CONTROL_MUST_BE_ROOT_ATTEMPT")
                if execution_kind in {"REPAIR_RERUN","REEXECUTION"}:
                    parent=db.execute("SELECT case_id,condition_id,attempt_no,repetition_index,state FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(supersedes_attempt_id,self.c.campaign_id)).fetchone()
                    if not parent or parent["condition_id"]!="C05" or parent["case_id"]!=case_id or parent["state"] in {"CREATED","RUNNING"} or attempt_no<=parent["attempt_no"]:
                        raise ValueError("C05_RERUN_PARENT_INVALID")
                    if repetition_index is not None and repetition_index!=parent["repetition_index"]:
                        raise ValueError("C05_RERUN_REPETITION_LINEAGE_MISMATCH")
                    repetition_index=parent["repetition_index"]
                    if not supersedes_attempt_id: raise ValueError("C05_RERUN_PARENT_REQUIRED")
            else:
                execution_kind=execution_kind or "STANDARD"
                if execution_kind not in {"STANDARD","REPAIR_RERUN"} or repetition_index is not None:
                    raise ValueError("NON_C05_ATTEMPT_KIND_INVALID")
                if execution_kind=="REPAIR_RERUN":
                    parent=db.execute("SELECT case_id,condition_id,state,attempt_no FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(supersedes_attempt_id,self.c.campaign_id)).fetchone()
                    if not parent or parent["condition_id"]!=cid or parent["case_id"]!=case_id or parent["state"] in {"CREATED","RUNNING"} or attempt_no<=parent["attempt_no"]:
                        raise ValueError("RERUN_PARENT_INVALID")
                elif supersedes_attempt_id is not None: raise ValueError("UNEXPECTED_RERUN_PARENT")
            if db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",(self.c.campaign_id,cid)).fetchone()["state"]!="IN_PROGRESS": raise DurableStoreError("ATTEMPT_CONDITION_NOT_ACTIVE")
            case_manifest_json=None; case_manifest_sha256=None
            if cid=="C05":
                case=self.c.registry.training_by_id.get(case_id)
                if case is None: raise ValueError("C05_CASE_NOT_IN_EXACT_SOURCE_REGISTRY")
                case_manifest={
                    "schema":"custoszv12.c05.case-manifest.v1","campaign_id":self.c.campaign_id,
                    "condition_id":"C05","case_id":case.case_id,"training_program_sha256":self.c.registry.training_program_sha256,
                    "contract_sha256":self.c.registry.contract_sha256,"section_sha256":case.section_sha256,
                    "title":case.title,"domain_id":case.domain_id,"domain_title":case.domain_title,
                    "source_operation":case.source_operation,"fixture_id":case.fixture_id,"seed":case.seed,
                    "fixture_spec":case.fixture_spec,"pass_criterion":case.pass_criterion,
                    "oracle_spec":case.oracle_spec,"source_section":case.section_text
                }
                case_manifest_json=canonical(case_manifest)
                case_manifest_sha256=sha(case_manifest_json.encode("utf-8"))
            aid=str(uuid.uuid4())
            db.execute("INSERT INTO v12_attempts(attempt_id,campaign_id,condition_id,case_id,attempt_no,state,executor_id,input_sha256,result_sha256,created_at,updated_at,execution_kind,repetition_index,oracle_sha256,supersedes_attempt_id,case_manifest_json,case_manifest_sha256,result_manifest_json,result_manifest_sha256) VALUES(?,?,?,?,?,'CREATED',?,?,NULL,?,?,?,?,NULL,?,?,?,NULL,NULL)",
                (aid,self.c.campaign_id,cid,case_id,attempt_no,executor_id,input_sha256,now(),now(),execution_kind,repetition_index,supersedes_attempt_id,case_manifest_json,case_manifest_sha256))
            self.c.store._insert_event(db,self.c.mission_id,"V12_ATTEMPT_CREATED",None,"CREATED",{"attempt_id":aid,"condition_id":cid,"case_id":case_id,"attempt_no":attempt_no,"execution_kind":execution_kind,"repetition_index":repetition_index,"supersedes_attempt_id":supersedes_attempt_id,"input_sha256":input_sha256,"case_manifest_sha256":case_manifest_sha256})
            db.commit(); return aid
        except sqlite3.IntegrityError as e: db.rollback(); raise DurableStoreError("ATTEMPT_ALREADY_EXISTS_OR_DUPLICATE_RERUN") from e
        except Exception: db.rollback(); raise
        finally: db.close()
    def mark_running(self,aid):
        db=self.c._tx()
        try:
            r=db.execute("SELECT state,condition_id,case_id FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(aid,self.c.campaign_id)).fetchone()
            if not r or r["state"]!="CREATED": raise DurableStoreError("ATTEMPT_NOT_CREATED_OR_UNKNOWN")
            db.execute("UPDATE v12_attempts SET state='RUNNING',updated_at=? WHERE attempt_id=?",(now(),aid))
            self.c.store._insert_event(db,self.c.mission_id,"V12_ATTEMPT_STARTED","CREATED","RUNNING",{"attempt_id":aid,"condition_id":r["condition_id"],"case_id":r["case_id"]})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    @staticmethod
    def _validate_c05_result_manifest(manifest,state,result_sha256,oracle_sha256,case_manifest_sha256,case_manifest):
        required={"schema","run_id","case_manifest_sha256","fixture_id","fixture_sha256","environment","action","logs","exit_code","metrics","evidence","result_sha256","oracle_result"}
        if not isinstance(manifest,dict) or required-set(manifest):
            raise ValueError("C05_RESULT_MANIFEST_REQUIRED_FIELDS_MISSING")
        if manifest["schema"]!="custoszv12.c05.result-manifest.v1" or not isinstance(manifest["run_id"],str) or not manifest["run_id"].strip():
            raise ValueError("C05_RESULT_MANIFEST_IDENTITY_INVALID")
        if manifest["case_manifest_sha256"]!=case_manifest_sha256:
            raise ValueError("C05_RESULT_MANIFEST_CASE_BINDING_MISMATCH")
        require_sha(manifest["fixture_sha256"],"C05_FIXTURE_SHA256")
        if manifest["fixture_id"]!=case_manifest.get("fixture_id") or manifest["action"]!=case_manifest.get("source_operation"):
            raise ValueError("C05_RESULT_FIXTURE_OR_ACTION_SOURCE_MISMATCH")
        if not isinstance(manifest["environment"],dict) or not manifest["environment"] or not manifest["environment"].get("name"):
            raise ValueError("C05_RESULT_ENVIRONMENT_EVIDENCE_REQUIRED")
        require_sha(manifest["environment"].get("sha256"),"C05_ENVIRONMENT_SHA256")
        if not isinstance(manifest["action"],str) or not manifest["action"].strip():
            raise ValueError("C05_RESULT_ACTION_REQUIRED")
        for field in ("logs","evidence"):
            items=manifest[field]
            if not isinstance(items,list) or not items:
                raise ValueError("C05_RESULT_"+field.upper()+"_REQUIRED")
            for item in items:
                if not isinstance(item,dict) or not isinstance(item.get("uri"),str) or not item["uri"].strip():
                    raise ValueError("C05_RESULT_EVIDENCE_ITEM_INVALID")
                if field=="evidence" and (not isinstance(item.get("kind"),str) or not item["kind"].strip()):
                    raise ValueError("C05_RESULT_EVIDENCE_KIND_REQUIRED")
                require_sha(item.get("sha256"),"C05_EVIDENCE_ITEM_SHA256")
        evidence_kinds={item.get("kind") for item in manifest["evidence"]}
        if not {"fixture","logs","oracle"}.issubset(evidence_kinds):
            raise ValueError("C05_RESULT_FIXTURE_LOG_AND_ORACLE_EVIDENCE_REQUIRED")
        if not isinstance(manifest["metrics"],dict):
            raise ValueError("C05_RESULT_METRICS_REQUIRED")
        if manifest["exit_code"] is not None and (isinstance(manifest["exit_code"],bool) or not isinstance(manifest["exit_code"],int)):
            raise ValueError("C05_RESULT_EXIT_CODE_INVALID")
        if manifest["exit_code"] is None and not (isinstance(manifest.get("exit_code_not_applicable_reason"),str) and manifest["exit_code_not_applicable_reason"].strip()):
            raise ValueError("C05_RESULT_EXIT_CODE_NOT_APPLICABLE_REASON_REQUIRED")
        if manifest["result_sha256"]!=result_sha256:
            raise ValueError("C05_RESULT_MANIFEST_RESULT_HASH_MISMATCH")
        oracle=manifest["oracle_result"]
        if not isinstance(oracle,dict) or oracle.get("verdict")!=state or oracle.get("sha256")!=oracle_sha256:
            raise ValueError("C05_RESULT_MANIFEST_ORACLE_BINDING_MISMATCH")
        require_sha(oracle_sha256,"ORACLE_SHA256")
        return canonical(manifest)

    def record_result(self,aid,state,result_sha256,oracle_sha256=None,result_manifest=None):
        if state not in {"PASS","FAIL","BLOCKED","INCONCLUSIVE","NOT_RUN"}: raise ValueError("ATTEMPT_RESULT_INVALID")
        require_sha(result_sha256,"RESULT_SHA256")
        if oracle_sha256 is not None: require_sha(oracle_sha256,"ORACLE_SHA256")
        db=self.c._tx()
        try:
            r=db.execute("SELECT state,condition_id,case_id,case_manifest_json,case_manifest_sha256 FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(aid,self.c.campaign_id)).fetchone()
            if not r or r["state"]!="RUNNING": raise DurableStoreError("ATTEMPT_MUST_BE_RUNNING_AND_UNFINALIZED")
            result_manifest_json=None; result_manifest_sha256=None
            if r["condition_id"]=="C05":
                if state=="NOT_RUN" or not r["case_manifest_sha256"] or result_manifest is None:
                    raise DurableStoreError("C05_COMPLETE_RESULT_AND_ORACLE_MANIFEST_REQUIRED")
                case_manifest=json.loads(r["case_manifest_json"])
                result_manifest_json=self._validate_c05_result_manifest(result_manifest,state,result_sha256,oracle_sha256,r["case_manifest_sha256"],case_manifest)
                result_manifest_sha256=sha(result_manifest_json.encode("utf-8"))
            db.execute("UPDATE v12_attempts SET state=?,result_sha256=?,oracle_sha256=?,result_manifest_json=?,result_manifest_sha256=?,updated_at=? WHERE attempt_id=?",
                (state,result_sha256,oracle_sha256,result_manifest_json,result_manifest_sha256,now(),aid))
            self.c.store._insert_event(db,self.c.mission_id,"V12_ATTEMPT_RESULT",r["state"],state,{"attempt_id":aid,"result_sha256":result_sha256,"oracle_sha256":oracle_sha256,"result_manifest_sha256":result_manifest_sha256}); db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    def audit_c05_population(self, expected_case_ids=None):
        expected=set(expected_case_ids if expected_case_ids is not None else
                     (f"MGL5-INF-{i:04d}" for i in range(1,1001)))
        if not expected or any(not re.fullmatch(r"MGL5-INF-\d{4}",x) for x in expected):
            raise ValueError("C05_EXPECTED_POPULATION_MUST_USE_CANONICAL_IDS")
        if expected_case_ids is None and len(expected)!=1000:
            raise ValueError("C05_EXPECTED_POPULATION_MUST_BE_1000_CANONICAL_IDS")
        with self.c.store._connect() as db:
            rows=[dict(x) for x in db.execute(
                "SELECT attempt_id,case_id,attempt_no,state,execution_kind,repetition_index,oracle_sha256,result_sha256,supersedes_attempt_id,case_manifest_json,case_manifest_sha256,result_manifest_json,result_manifest_sha256 "
                "FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' ORDER BY case_id,attempt_no",
                (self.c.campaign_id,))]
            event_rows=[dict(x) for x in db.execute(
                "SELECT event_type,payload_json FROM v11_events WHERE mission_id=? AND event_type IN ('V12_ATTEMPT_CREATED','V12_ATTEMPT_RESULT') ORDER BY sequence",
                (self.c.mission_id,))]
        events={}
        for event in event_rows:
            try:
                payload=json.loads(event["payload_json"])
                events.setdefault(payload.get("attempt_id"),{})[event["event_type"]]=payload
            except (TypeError,json.JSONDecodeError):
                continue
        by_case={}
        for row in rows: by_case.setdefault(row["case_id"],[]).append(row)
        observed=set(by_case); incomplete=[]; repaired=0; unresolved=0; historical_failures=0
        terminal={"PASS","FAIL","BLOCKED","INCONCLUSIVE"}
        for case_id,case_rows in by_case.items():
            problems=[]
            if case_id not in self.c.registry.training_by_id:
                problems.append("CASE_NOT_IN_HASH_BOUND_TRAINING_REGISTRY")
            children={}
            for row in case_rows:
                if row["supersedes_attempt_id"]:
                    children.setdefault(row["supersedes_attempt_id"],[]).append(row)
                if row["state"] not in terminal:
                    problems.append("ATTEMPT_NOT_TERMINAL")
                if not row["result_sha256"]:
                    problems.append("ATTEMPT_RESULT_EVIDENCE_MISSING")
                if not row["oracle_sha256"]:
                    problems.append("ATTEMPT_ORACLE_EVIDENCE_MISSING")
                case=row["case_manifest_json"]; result=row["result_manifest_json"]
                create_event=events.get(row["attempt_id"],{}).get("V12_ATTEMPT_CREATED")
                result_event=events.get(row["attempt_id"],{}).get("V12_ATTEMPT_RESULT")
                if not create_event or create_event.get("case_manifest_sha256")!=row["case_manifest_sha256"]:
                    problems.append("CASE_MANIFEST_EVENT_BINDING_MISMATCH")
                if not result_event or result_event.get("result_manifest_sha256")!=row["result_manifest_sha256"]:
                    problems.append("RESULT_MANIFEST_EVENT_BINDING_MISMATCH")
                if not case or not row["case_manifest_sha256"] or sha(case.encode("utf-8"))!=row["case_manifest_sha256"]:
                    problems.append("CASE_MANIFEST_MISSING_OR_TAMPERED")
                else:
                    try:
                        cm=json.loads(case); definition=self.c.registry.training_by_id[case_id]
                        if (cm.get("case_id")!=case_id or cm.get("condition_id")!="C05" or
                            cm.get("contract_sha256")!=self.c.registry.contract_sha256 or
                            cm.get("training_program_sha256")!=self.c.registry.training_program_sha256 or
                            cm.get("section_sha256")!=definition.section_sha256 or
                            cm.get("source_section")!=definition.section_text):
                            problems.append("CASE_MANIFEST_SOURCE_BINDING_MISMATCH")
                    except (KeyError,TypeError,json.JSONDecodeError):
                        problems.append("CASE_MANIFEST_INVALID")
                if not result or not row["result_manifest_sha256"] or sha(result.encode("utf-8"))!=row["result_manifest_sha256"]:
                    problems.append("RESULT_MANIFEST_MISSING_OR_TAMPERED")
                else:
                    try:
                        rm=json.loads(result)
                        cm=json.loads(case)
                        self._validate_c05_result_manifest(rm,row["state"],row["result_sha256"],row["oracle_sha256"],row["case_manifest_sha256"],cm)
                    except (TypeError,ValueError,json.JSONDecodeError):
                        problems.append("RESULT_MANIFEST_INVALID")
                if row["state"] in {"FAIL","BLOCKED","INCONCLUSIVE"}:
                    historical_failures+=1
            roots=[x for x in case_rows if not x["supersedes_attempt_id"]]
            normal=[x for x in roots if x["execution_kind"]=="NORMAL_REPETITION"]
            negative=[x for x in roots if x["execution_kind"]=="NEGATIVE_CONTROL"]
            boundary=[x for x in roots if x["execution_kind"]=="BOUNDARY_CONTROL"]
            if {x["repetition_index"] for x in normal}!={1,2,3} or len(normal)!=3:
                problems.append("THREE_NORMAL_REPETITIONS_REQUIRED")
            if len(negative)!=1: problems.append("EXACTLY_ONE_NEGATIVE_CONTROL_REQUIRED")
            if len(boundary)!=1: problems.append("EXACTLY_ONE_BOUNDARY_CONTROL_REQUIRED")
            for root in roots:
                current=root; seen=set()
                while children.get(current["attempt_id"]):
                    if current["attempt_id"] in seen or len(children[current["attempt_id"]])!=1:
                        problems.append("RERUN_LINEAGE_INVALID"); break
                    seen.add(current["attempt_id"]); current=children[current["attempt_id"]][0]
                    repaired+=1
                if current["state"] not in terminal or not current["result_sha256"] or not current["oracle_sha256"]:
                    unresolved+=1
            if problems:
                incomplete.append({"case_id":case_id,"problems":sorted(set(problems))})
        missing=sorted(expected-observed)
        unexpected=sorted(observed-expected)
        execution_complete=observed==expected and not incomplete
        all_cases_pass=execution_complete and unresolved==0 and all(
            x["state"]=="PASS" for x in rows if not any(
                child["supersedes_attempt_id"]==x["attempt_id"] for child in rows))
        return {
            "expected_count":len(expected),"observed_case_count":len(observed),
            "missing_case_ids":missing,"unexpected_case_ids":unexpected,
            "incomplete_cases":incomplete,"attempt_count":len(rows),
            "repair_or_reexecution_count":repaired,"unresolved_attempt_chains":unresolved,
            "historical_failure_attempts":historical_failures,
            "execution_complete":execution_complete,"population_complete":execution_complete,
            "all_cases_pass":all_cases_pass
        }

    def audit_c08_closure(self, expected_case_ids=None):
        audit=self.audit_c05_population(expected_case_ids=expected_case_ids)
        if not audit["execution_complete"]:
            return {**audit,"closure_complete":False,"closure_reason":"C05_EXECUTION_POPULATION_INCOMPLETE"}
        with self.c.store._connect() as db:
            rows=[dict(x) for x in db.execute(
                "SELECT attempt_id,case_id,state,execution_kind,supersedes_attempt_id "
                "FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' ORDER BY case_id,attempt_no",
                (self.c.campaign_id,))]
        by_case={}
        for row in rows: by_case.setdefault(row["case_id"],[]).append(row)
        unresolved=[]
        for case_id,case_rows in by_case.items():
            children={}
            for row in case_rows:
                if row["supersedes_attempt_id"]:
                    children.setdefault(row["supersedes_attempt_id"],[]).append(row)
            roots=[x for x in case_rows if not x["supersedes_attempt_id"]]
            for root in roots:
                current=root; seen=set()
                while children.get(current["attempt_id"]):
                    if current["attempt_id"] in seen or len(children[current["attempt_id"]])!=1:
                        unresolved.append({"case_id":case_id,"attempt_id":root["attempt_id"],"reason":"RERUN_LINEAGE_INVALID"})
                        break
                    seen.add(current["attempt_id"]); current=children[current["attempt_id"]][0]
                if current["state"]!="PASS":
                    unresolved.append({"case_id":case_id,"attempt_id":root["attempt_id"],"reason":"LATEST_RESULT_NOT_PASS"})
                if root["state"]!="PASS" and current["attempt_id"]==root["attempt_id"]:
                    unresolved.append({"case_id":case_id,"attempt_id":root["attempt_id"],"reason":"FAILED_CASE_NOT_REEXECUTED"})
        return {**audit,"closure_complete":not unresolved,"closure_unresolved":unresolved,
                "closure_reason":"ALL_1000_CASE_CHAINS_PASS" if not unresolved else "UNRESOLVED_CASE_CHAINS"}

class IndependentValidationAdapter:
    def __init__(self,signature_verifier:Callable[[dict],bool]):
        if not callable(signature_verifier): raise ValueError("VALIDATOR_SIGNATURE_VERIFIER_REQUIRED")
        self.verify_signature=signature_verifier
    def verify(self,receipt,executor_id):
        fields={"validator_id","executor_id","verdict","acceptance_sha256","contract_section_sha256","evidence_sha256","receipt_sha256","independent_validation","criteria_coverage_complete","criteria_results","signature"}
        if not isinstance(receipt,dict) or fields-set(receipt): raise ValueError("VALIDATION_RECEIPT_INCOMPLETE")
        material={k:v for k,v in receipt.items() if k not in {"receipt_sha256","signature"}}
        if receipt["receipt_sha256"]!=sha(canonical(material).encode("utf-8")):
            raise DurableStoreError("VALIDATION_RECEIPT_CANONICAL_HASH_MISMATCH")
        if receipt["executor_id"]!=executor_id or receipt["validator_id"]==executor_id or receipt["independent_validation"] is not True or not self.verify_signature(receipt):
            raise DurableStoreError("INDEPENDENT_VALIDATOR_SIGNATURE_OR_SEPARATION_FAILED")
        for k in ("acceptance_sha256","contract_section_sha256","evidence_sha256","receipt_sha256"): require_sha(receipt[k],k.upper())
        return dict(receipt)

class AcceptanceGate:
    def __init__(self,c,adapter): self.c,self.adapter=c,adapter
    def accept(self,cid,receipt,executor_id): return self.c._accept(cid,self.adapter.verify(receipt,executor_id))

class BoundedMissionScheduler:
    LIMIT=2
    def __init__(self,controller): self.c=controller
    def enqueue(self,plan_id,plan_sha256,intensity="INTENSIVE"):
        require_sha(plan_sha256,"PLAN_SHA256")
        if not plan_id or intensity not in {"INTENSIVE","NORMAL"}: raise ValueError("TASK_PLAN_OR_INTENSITY_INVALID")
        tid=str(uuid.uuid4()); db=self.c._tx()
        try:
            db.execute("INSERT INTO v12_tasks VALUES(?,?,?,?,?,'PENDING',NULL,NULL,NULL,?,?)",(tid,self.c.campaign_id,plan_id,plan_sha256,intensity,now(),now()))
            self.c.store._insert_event(db,self.c.mission_id,"V12_TASK_ENQUEUED",None,"PENDING",{"task_id":tid,"plan_id":plan_id,"plan_sha256":plan_sha256,"intensity":intensity})
            db.commit(); return tid
        except Exception: db.rollback(); raise
        finally: db.close()
    def approve(self,tid,user_id,plan_sha256):
        require_sha(plan_sha256,"APPROVED_PLAN_SHA256")
        if not user_id: raise ValueError("USER_APPROVAL_ID_REQUIRED")
        db=self.c._tx()
        try:
            cur=db.execute("UPDATE v12_tasks SET approved_by=?,approval_sha256=?,updated_at=? WHERE task_id=? AND campaign_id=? AND state='PENDING' AND plan_sha256=?",(user_id,plan_sha256,now(),tid,self.c.campaign_id,plan_sha256))
            if cur.rowcount!=1: raise DurableStoreError("APPROVAL_MISSING_OR_PLAN_CHANGED")
            self.c.store._insert_event(db,self.c.mission_id,"V12_TASK_APPROVED", "PENDING","APPROVED",{"task_id":tid,"user_id":user_id,"plan_sha256":plan_sha256})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    def claim_next(self):
        db=self.c._tx()
        try:
            active=db.execute("SELECT COUNT(*) n FROM v12_tasks WHERE state='ACTIVE' AND intensity='INTENSIVE'").fetchone()["n"]
            used={r["slot"] for r in db.execute("SELECT slot FROM v12_tasks WHERE slot IS NOT NULL")}
            available=next((i for i in (1,2) if i not in used),None)
            rows=db.execute("SELECT * FROM v12_tasks WHERE campaign_id=? AND state='PENDING' AND approved_by IS NOT NULL ORDER BY created_at,task_id",(self.c.campaign_id,)).fetchall()
            row=None; slot=None
            for candidate in rows:
                if candidate["intensity"]=="NORMAL":
                    row=candidate; break
                if candidate["intensity"]=="INTENSIVE" and active<self.LIMIT and available is not None:
                    row=candidate; slot=available; break
            if not row: db.commit(); return None
            db.execute("UPDATE v12_tasks SET state='ACTIVE',slot=?,updated_at=? WHERE task_id=? AND state='PENDING'",(slot,now(),row["task_id"]))
            self.c.store._insert_event(db,self.c.mission_id,"V12_TASK_CLAIMED","PENDING","ACTIVE",{"task_id":row["task_id"],"slot":slot,"intensity":row["intensity"]})
            db.commit(); result=dict(row); result.update(state="ACTIVE",slot=slot); return result
        except Exception: db.rollback(); raise
        finally: db.close()
    def finish(self,tid,state):
        if state not in {"COMPLETED","FAILED","BLOCKED","PAUSED","CANCELLED"}: raise ValueError("TASK_STATE_INVALID")
        db=self.c._tx()
        try:
            r=db.execute("SELECT state,slot FROM v12_tasks WHERE task_id=? AND campaign_id=?",(tid,self.c.campaign_id)).fetchone()
            if not r or r["state"]!="ACTIVE": raise DurableStoreError("TASK_NOT_ACTIVE")
            db.execute("UPDATE v12_tasks SET state=?,slot=NULL,updated_at=? WHERE task_id=?",(state,now(),tid))
            self.c.store._insert_event(db,self.c.mission_id,"V12_TASK_FINISHED",r["state"],state,{"task_id":tid,"previous_slot":r["slot"]}); db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
    def snapshot(self):
        with self.c.store._connect() as db:
            rows=[dict(x) for x in db.execute("SELECT * FROM v12_tasks WHERE campaign_id=? ORDER BY created_at,task_id",(self.c.campaign_id,))]
        return {"limit":2,"active_intensive":sum(x["state"]=="ACTIVE" and x["intensity"]=="INTENSIVE" for x in rows),"active_total":sum(x["state"]=="ACTIVE" for x in rows),"pending":sum(x["state"]=="PENDING" for x in rows),"tasks":rows}

class FailureRegistry:
    def __init__(self,c): self.c=c
    def record(self,cid,classification,evidence_sha256,attempt_id=None,root_cause=None):
        self.c.registry.get(cid); require_sha(evidence_sha256,"FAILURE_EVIDENCE_SHA256")
        if not classification: raise ValueError("FAILURE_CLASSIFICATION_REQUIRED")
        fid=str(uuid.uuid4()); db=self.c._tx()
        try:
            if attempt_id:
                a=db.execute("SELECT condition_id FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(attempt_id,self.c.campaign_id)).fetchone()
                if not a or a["condition_id"]!=cid: raise DurableStoreError("FAILURE_ATTEMPT_SCOPE_MISMATCH")
            db.execute("INSERT INTO v12_failures(failure_id,campaign_id,condition_id,attempt_id,classification,evidence_sha256,root_cause,state,created_at) VALUES(?,?,?,?,?,?,?,'OPEN',?)",(fid,self.c.campaign_id,cid,attempt_id,classification,evidence_sha256,root_cause,now()))
            self.c.store._insert_event(db,self.c.mission_id,"V12_FAILURE_RECORDED",None,"OPEN",{"failure_id":fid,"condition_id":cid,"attempt_id":attempt_id,"evidence_sha256":evidence_sha256})
            db.commit(); return fid
        except Exception: db.rollback(); raise
        finally: db.close()
    def record_repair(self,fid,diff_sha256,commit_sha,test_report_sha256,validator_id):
        require_sha(diff_sha256,"DIFF_SHA256"); require_sha(test_report_sha256,"TEST_REPORT_SHA256")
        if not re.fullmatch(r"[0-9a-f]{40}",commit_sha) or not validator_id: raise ValueError("REPAIR_VALIDATION_FIELDS_INVALID")
        rid=str(uuid.uuid4()); db=self.c._tx()
        try:
            failure=db.execute("SELECT condition_id,state FROM v12_failures WHERE failure_id=? AND campaign_id=?",(fid,self.c.campaign_id)).fetchone()
            if not failure or failure["state"]!="OPEN": raise DurableStoreError("OPEN_FAILURE_NOT_FOUND")
            binding=self.c.registry.require_adapter(failure["condition_id"])
            if validator_id!=binding["validator_key"]: raise DurableStoreError("REPAIR_VALIDATOR_IDENTITY_MISMATCH")
            db.execute("INSERT INTO v12_repairs VALUES(?,?,?,?,?,?,?)",(rid,fid,diff_sha256,commit_sha,test_report_sha256,validator_id,now()))
            self.c.store._insert_event(db,self.c.mission_id,"V12_REPAIR_RECORDED",None,"RECORDED",{"failure_id":fid,"repair_id":rid,"diff_sha256":diff_sha256,"commit_sha":commit_sha,"test_report_sha256":test_report_sha256,"validator_id":validator_id})
            db.commit(); return rid
        except Exception: db.rollback(); raise
        finally: db.close()
    def close(self,fid,rerun_attempt_id,validation_receipt,executor_id,validation_adapter):
        if not isinstance(validation_adapter,IndependentValidationAdapter): raise ValueError("INDEPENDENT_VALIDATION_ADAPTER_REQUIRED")
        receipt=validation_adapter.verify(validation_receipt,executor_id)
        if receipt.get("verdict")!="PASS": raise DurableStoreError("FAILURE_CLOSURE_VALIDATION_NOT_PASS")
        validation_sha256=sha(canonical(receipt).encode("utf-8"))
        db=self.c._tx()
        try:
            failure=db.execute("SELECT condition_id,attempt_id,state FROM v12_failures WHERE failure_id=? AND campaign_id=?",(fid,self.c.campaign_id)).fetchone()
            if not failure or failure["state"]!="OPEN": raise DurableStoreError("FAILURE_NOT_OPEN")
            binding=self.c.registry.require_adapter(failure["condition_id"])
            if receipt["validator_id"]!=binding["validator_key"]: raise DurableStoreError("FAILURE_CLOSURE_VALIDATOR_MISMATCH")
            rerun=db.execute("SELECT condition_id,case_id,state,executor_id FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(rerun_attempt_id,self.c.campaign_id)).fetchone()
            if not rerun or rerun["condition_id"]!=failure["condition_id"] or rerun["state"]!="PASS" or rerun["executor_id"]!=executor_id:
                raise DurableStoreError("FAILURE_CLOSURE_REEXECUTION_NOT_PASS")
            if failure["attempt_id"]:
                original=db.execute("SELECT case_id FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(failure["attempt_id"],self.c.campaign_id)).fetchone()
                if not original or original["case_id"]!=rerun["case_id"]: raise DurableStoreError("FAILURE_CLOSURE_CASE_MISMATCH")
                current=rerun_attempt_id; lineage=set(); linked=False
                while current:
                    if current in lineage: raise DurableStoreError("FAILURE_RERUN_LINEAGE_CYCLE")
                    lineage.add(current)
                    if current==failure["attempt_id"]: linked=True; break
                    parent=db.execute("SELECT supersedes_attempt_id FROM v12_attempts WHERE attempt_id=? AND campaign_id=?",(current,self.c.campaign_id)).fetchone()
                    current=parent["supersedes_attempt_id"] if parent else None
                if not linked: raise DurableStoreError("FAILURE_CLOSURE_RERUN_NOT_LINKED_TO_ORIGINAL")
            if not db.execute("SELECT 1 FROM v12_repairs WHERE failure_id=? AND validator_id=?",(fid,receipt["validator_id"])).fetchone(): raise DurableStoreError("FAILURE_REPAIR_EVIDENCE_REQUIRED")
            db.execute("UPDATE v12_failures SET state='CLOSED',closure_attempt_id=?,closure_validation_sha256=?,closed_at=? WHERE failure_id=?",(rerun_attempt_id,validation_sha256,now(),fid))
            self.c.store._insert_event(db,self.c.mission_id,"V12_FAILURE_CLOSED","OPEN","CLOSED",{"failure_id":fid,"rerun_attempt_id":rerun_attempt_id,"validation_sha256":validation_sha256,"validator_id":receipt["validator_id"]})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()

class RecoverySupervisor:
    def __init__(self,store,scheduler): self.store,self.scheduler=store,scheduler
    def inspect(self,campaign_id,remote_reconciler=None):
        integrity=self.store.verify_integrity()
        if integrity.get("status")!="PASS": raise DurableStoreError("RECOVERY_DB_INTEGRITY_FAILED")
        with self.store._connect() as db:
            c=db.execute("SELECT * FROM v12_campaigns WHERE campaign_id=?",(campaign_id,)).fetchone()
            if not c: raise DurableStoreError("CAMPAIGN_NOT_FOUND")
            conditions=[dict(x) for x in db.execute("SELECT * FROM v12_conditions WHERE campaign_id=? AND state IN ('IN_PROGRESS','BLOCKED','FAILED','AWAITING_VALIDATION','REOPENED') ORDER BY ordinal",(campaign_id,))]
            missing_adapters=[x["condition_id"] for x in db.execute("SELECT condition_id FROM v12_conditions WHERE campaign_id=? AND (executor_key IS NULL OR validator_key IS NULL) ORDER BY ordinal",(campaign_id,))]
            tasks=[dict(x) for x in db.execute("SELECT * FROM v12_tasks WHERE campaign_id=? AND state IN ('ACTIVE','PENDING','PAUSED') ORDER BY created_at",(campaign_id,))]
            attempts=[dict(x) for x in db.execute("SELECT attempt_id,condition_id,case_id,attempt_no,state,execution_kind,updated_at FROM v12_attempts WHERE campaign_id=? AND state IN ('CREATED','RUNNING') ORDER BY updated_at",(campaign_id,))]
            effects=[dict(x) for x in db.execute("SELECT * FROM v11_effects WHERE mission_id=? AND state='PREPARED' ORDER BY created_at",(c["mission_id"],))]
            checkpoints=[]
            missing_checkpoints=[]
            for x in conditions:
                r=db.execute("SELECT * FROM v12_checkpoints WHERE campaign_id=? AND condition_id=? ORDER BY sequence DESC LIMIT 1",(campaign_id,x["condition_id"])).fetchone()
                if r:
                    b=bytes(r["payload"])
                    if sha(b)!=r["payload_sha256"]: raise DurableStoreError("CHECKPOINT_DIGEST_MISMATCH")
                    CheckpointSchema.decode(b); checkpoints.append({"condition_id":x["condition_id"],"sequence":r["sequence"],"sha256":r["payload_sha256"]})
                else:
                    missing_checkpoints.append(x["condition_id"])
        remote=[]
        if remote_reconciler:
            for effect in effects:
                outcome=remote_reconciler(effect)
                if outcome not in {"FOUND","ABSENT_CONFIRMED","UNKNOWN"}: raise DurableStoreError("REMOTE_RECONCILIATION_RESULT_INVALID")
                remote.append({"idempotency_key":effect["idempotency_key"],"effect_id":effect["effect_id"],"outcome":outcome,"action":{"FOUND":"ADOPT_WITH_FENCED_RECEIPT","ABSENT_CONFIRMED":"SAFE_TO_RETRY_AFTER_FENCE","UNKNOWN":"HOLD"}[outcome]})
        status="PASS"
        if missing_checkpoints: status="HOLD_MISSING_SEMANTIC_CHECKPOINT"
        elif missing_adapters: status="HOLD_CONDITION_ADAPTER_REGISTRY_INCOMPLETE"
        elif effects and remote_reconciler is None: status="HOLD_REMOTE_RECONCILIATION_REQUIRED"
        elif effects and any(x["action"]=="HOLD" for x in remote): status="HOLD_REMOTE_STATE_AMBIGUOUS"
        elif effects: status="READY_FOR_FENCED_RECONCILIATION"
        elif any(x["state"]=="RUNNING" for x in attempts): status="HOLD_INCOMPLETE_ATTEMPT_REQUIRES_RECONCILIATION"
        elif conditions or tasks or attempts: status="READY_FOR_EXECUTOR_RESUME"
        return {"status":status,"campaign_id":campaign_id,"integrity":integrity,"conditions":conditions,"tasks":tasks,"attempts":attempts,"effects_prepared":effects,"checkpoints":checkpoints,"missing_checkpoints":missing_checkpoints,"missing_adapters":missing_adapters,"remote":remote,"blind_redispatch":False}

class StartupService:
    def __init__(self,store): self.store=store
    def recover_on_startup(self,campaign_id,remote_reconciler=None,resume_handler=None):
        integrity=self.store.verify_integrity()
        if integrity.get("status")!="PASS": raise DurableStoreError("STARTUP_FAIL_CLOSED")
        with self.store._connect() as db:
            c=db.execute("SELECT mission_id FROM v12_campaigns WHERE campaign_id=?",(campaign_id,)).fetchone()
        if not c: raise DurableStoreError("CAMPAIGN_NOT_FOUND")
        report=RecoverySupervisor(self.store,None).inspect(campaign_id,remote_reconciler=remote_reconciler)
        report["startup"]="RECOVERY_INVENTORY_COMPLETE"
        report["execution_resumed"]=False
        report["automatic_redispatch"]=False
        pending=bool(report["conditions"] or report["tasks"] or report["attempts"] or report["effects_prepared"])
        if pending and report["status"] in {"PASS","READY_FOR_EXECUTOR_RESUME","READY_FOR_FENCED_RECONCILIATION"}:
            if resume_handler is None:
                report["status"]="HOLD_EXECUTOR_ADAPTER_NOT_REGISTERED"
                report["reason"]="REGISTERED_RESUME_HANDLER_REQUIRED"
                return report
            result=resume_handler(report)
            if not isinstance(result,dict) or not isinstance(result.get("owner_id"),str) or not result["owner_id"].strip() or isinstance(result.get("fencing_token"),bool) or not isinstance(result.get("fencing_token"),int) or result["fencing_token"]<1 or result.get("status") not in {"RESUMED","WAITING_EXTERNAL","COMPLETED","HOLD"}:
                raise DurableStoreError("RESUME_HANDLER_DID_NOT_RETURN_FENCED_RESULT")
            with self.store._connect() as lease_db:
                self.store._assert_fence(lease_db,c["mission_id"],result["owner_id"],result["fencing_token"])
            report["resume_result"]=result
            report["execution_resumed"]=result["status"] in {"RESUMED","COMPLETED"}
            report["status"]=result["status"]
            report["reason"]="REGISTERED_HANDLER_RESULT"
        elif not pending and report["status"]=="PASS":
            report["reason"]="NO_PENDING_CAMPAIGN_WORK"
        else:
            report["reason"]="FAIL_CLOSED_RECOVERY_GATE"
        return report
