#!/usr/bin/env python3
"""OS-isolated, independently signed C06-C26 condition evidence validator."""
from __future__ import annotations
import base64, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import condition_adapters_c06_c26 as adapters
from condition_adapters_c06_c26 import _adjudicate_condition
PRIVATE=Path(os.environ.get('CUSTOSZ_VALIDATOR_PRIVATE_DIR','/var/lib/custosz-validator/private'))

def canonical(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
 req=json.load(sys.stdin)
 report_dir=Path(req.get('reports_dir', str(adapters.REPORTS))).resolve()
 permitted=[Path('/var/lib/custosz/reports').resolve(), adapters.S3.resolve()]
 if not any(report_dir==base or base in report_dir.parents for base in permitted):
  raise ValueError('CONDITION_REPORTS_PATH_NOT_AUTHORIZED')
 adapters.REPORTS=report_dir
 cid=req.get('condition_id'); evidence=Path(req.get('evidence_dir','')).resolve()
 if not isinstance(cid,str) or cid not in {f'C{i:02d}' for i in range(6,27)}: raise ValueError('CONDITION_ID_INVALID')
 if not evidence.is_dir(): raise FileNotFoundError('CONDITION_EVIDENCE_DIR_MISSING')
 receipt=_adjudicate_condition(cid,evidence)
 key=PRIVATE/f'{cid}.pem'
 if not key.is_file(): raise FileNotFoundError('INDEPENDENT_VALIDATOR_PRIVATE_KEY_MISSING:'+cid)
 payload=canonical(receipt)
 with tempfile.TemporaryDirectory(prefix='custosz-condition-validator-') as td:
  raw=Path(td)/'receipt.json'; sig=Path(td)/'receipt.sig'; raw.write_bytes(payload)
  subprocess.run(['/usr/bin/openssl','pkeyutl','-sign','-inkey',str(key),'-rawin','-in',str(raw),'-out',str(sig)],check=True,capture_output=True)
  signature=sig.read_bytes()
 signed=dict(receipt); signed['receipt_sha256']=sha(payload); signed['signature']=base64.b64encode(signature).decode('ascii')
 print(json.dumps(signed,ensure_ascii=False,sort_keys=True))
if __name__=='__main__': main()
