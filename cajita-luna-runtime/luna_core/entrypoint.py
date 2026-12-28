#!/usr/bin/env python3
"""Certified METAGENTE LUNA runtime embedded in the Cajita LOUKSNA core."""
from __future__ import annotations
import argparse,base64,hashlib,inspect,json,os,subprocess,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode = True

def _sha(b): return hashlib.sha256(b).hexdigest()
def _canon(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def _safe(root,rel):
 p=(root/rel)
 if p.is_symlink(): raise RuntimeError('LUNA_SYMLINK_REJECTED:'+rel)
 p=p.resolve(strict=True)
 if not p.is_relative_to(root.resolve()) or not p.is_file(): raise RuntimeError('LUNA_PATH_INVALID:'+rel)
 return p

def verify_installation(package_root=None):
 root=Path(package_root).resolve() if package_root else Path(__file__).resolve().parent
 mp=_safe(root,'manifest.json'); manifest=json.loads(mp.read_text())
 if manifest.get('schema')!='louksna.luna-core-product-payload.v1': raise RuntimeError('LUNA_PRODUCT_MANIFEST_SCHEMA')
 rows=manifest.get('files',[])
 if not rows or _sha(_canon(rows))!=manifest.get('package_tree_sha256'): raise RuntimeError('LUNA_PRODUCT_TREE_DIGEST')
 for row in rows:
  p=_safe(root,row['path']); b=p.read_bytes()
  if len(b)!=row['bytes'] or _sha(b)!=row['sha256']: raise RuntimeError('LUNA_PRODUCT_FILE_HASH:'+row['path'])
 certdir=root/'certification'; cert=json.loads(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION.json').read_text())
 cm=json.loads(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION_MANIFEST.json').read_text())
 receipt=json.loads(_safe(certdir,'METAGENTE_LUNA_INDEPENDENT_VALIDATION.json').read_text())
 if cert.get('status')!='CERTIFIED' or cert.get('agent')!='METAGENTE_LUNA' or cert.get('identity')!='LUNA': raise RuntimeError('LUNA_CERTIFICATE_IDENTITY')
 if _sha(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION_MANIFEST.json').read_bytes())!=cert.get('manifest_sha256'): raise RuntimeError('LUNA_CERTIFICATE_MANIFEST_HASH')
 if receipt.get('verdict')!='PASS' or receipt.get('validator_id')!='CUSTOSZ_V12_C10_VALIDATOR_V1' or receipt.get('execution_identity')!='custosz-validator' or receipt.get('separate_from_producer') is not True: raise RuntimeError('LUNA_INDEPENDENT_RECEIPT_IDENTITY')
 if receipt.get('certificate_sha256')!=_sha(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION.json').read_bytes()): raise RuntimeError('LUNA_RECEIPT_CERTIFICATE_BINDING')
 if receipt.get('manifest_sha256')!=_sha(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION_MANIFEST.json').read_bytes()): raise RuntimeError('LUNA_RECEIPT_MANIFEST_BINDING')
 payload={k:v for k,v in receipt.items() if k not in ('receipt_sha256','signature')}
 raw=_canon(payload)
 if _sha(raw)!=receipt.get('receipt_sha256'): raise RuntimeError('LUNA_RECEIPT_DIGEST')
 with tempfile.TemporaryDirectory(prefix='luna-cert-verify-') as td:
  inp=Path(td)/'receipt.json'; sig=Path(td)/'receipt.sig'; inp.write_bytes(raw); sig.write_bytes(base64.b64decode(receipt['signature'],validate=True))
  p=subprocess.run(['/usr/bin/openssl','pkeyutl','-verify','-pubin','-inkey',str(_safe(certdir,'CUSTOSZ_V12_C10_VALIDATOR_V1.pem')),'-rawin','-in',str(inp),'-sigfile',str(sig)],capture_output=True)
 if p.returncode: raise RuntimeError('LUNA_INDEPENDENT_SIGNATURE_INVALID')
 if cm.get('frozen_commit')!=cert.get('frozen_commit') or cm.get('source_tree_sha256')!=cert.get('source_tree_sha256'): raise RuntimeError('LUNA_FROZEN_SOURCE_BINDING')
 src_rows=cm.get('source_inventory',[])
 if _sha(_canon(src_rows))!=cm.get('source_tree_sha256'): raise RuntimeError('LUNA_FROZEN_SOURCE_INVENTORY_DIGEST')
 for row in src_rows:
  p=_safe(root,'frozen_source/'+row['path']); b=p.read_bytes()
  if len(b)!=row['bytes'] or _sha(b)!=row['sha256']: raise RuntimeError('LUNA_FROZEN_SOURCE_HASH:'+row['path'])
 src=root/'frozen_source/missions/training-alta-resolucion-20261123/s3/src'
 if str(src) not in sys.path: sys.path.insert(0,str(src))
 from metagente_luna_s3.registry import REGISTRY
 if len(REGISTRY)!=len(cm['interfaces']) or len(REGISTRY)<400: raise RuntimeError('LUNA_CAPABILITY_REGISTRY_COUNT')
 return {'status':'PASS','agent':'METAGENTE_LUNA','identity':'LUNA','version':cert['version'],'frozen_commit':cert['frozen_commit'],'certificate_sha256':_sha(_safe(certdir,'METAGENTE_LUNA_CERTIFICATION.json').read_bytes()),'source_tree_sha256':cert['source_tree_sha256'],'source_file_count':len(src_rows),'capability_count':len(REGISTRY),'independent_validator':receipt['validator_id'],'independent_receipt_sha256':receipt['receipt_sha256']}

def dispatch(capability_id,arguments):
 state=verify_installation()
 root=Path(__file__).resolve().parent; src=root/'frozen_source/missions/training-alta-resolucion-20261123/s3/src'
 if str(src) not in sys.path: sys.path.insert(0,str(src))
 from metagente_luna_s3.registry import REGISTRY,EXECUTORS,ORACLES
 if capability_id not in REGISTRY: raise ValueError('LUNA_CAPABILITY_NOT_REGISTERED')
 if not isinstance(arguments,dict): raise ValueError('LUNA_ARGUMENTS_MUST_BE_OBJECT')
 cap=REGISTRY[capability_id]; producer=EXECUTORS[capability_id]; oracle=ORACLES[cap.oracle_id]
 if producer.__module__==oracle.__module__: raise RuntimeError('LUNA_PRODUCER_ORACLE_NOT_INDEPENDENT')
 try:
  import jsonschema; jsonschema.validate(arguments,cap.input_schema)
 except ImportError as exc: raise RuntimeError('LUNA_JSON_SCHEMA_VALIDATOR_UNAVAILABLE') from exc
 observed=producer(**arguments)
 params=list(inspect.signature(oracle).parameters)
 verdict=oracle(arguments,observed) if params and params[0] in ('arguments','args','request','input') else oracle(next(iter(arguments.values())),observed) if len(arguments)==1 and params and params[0] in arguments else oracle(arguments,observed)
 ok=verdict.get('ok') is True
 return {'status':'PASS' if ok else 'FAIL','agent':'METAGENTE_LUNA','identity':'LUNA','version':state['version'],'capability_id':capability_id,'oracle_id':cap.oracle_id,'producer_module':producer.__module__,'oracle_module':oracle.__module__,'observed':observed,'independent_verdict':verdict,'certification':state['certificate_sha256']}

def main(argv=None):
 ap=argparse.ArgumentParser(); g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--self-test',action='store_true'); g.add_argument('--dispatch-json')
 a=ap.parse_args(argv)
 try:
  if a.self_test: out=verify_installation()
  else:
   req=json.loads(Path(a.dispatch_json).read_text()); out=dispatch(req['capability_id'],req['arguments'])
  print(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)); return 0 if out.get('status')=='PASS' else 3
 except Exception as exc:
  print(json.dumps({'status':'FAIL_CLOSED','error_type':type(exc).__name__,'reason':str(exc)[:500],'execution_authorized':False},ensure_ascii=False)); return 2
if __name__=='__main__': raise SystemExit(main())
