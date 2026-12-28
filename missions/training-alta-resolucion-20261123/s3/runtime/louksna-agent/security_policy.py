"""Fail-closed security policy for task, repository, path and command isolation."""
from __future__ import annotations
import hashlib,re,shlex
from pathlib import Path
from urllib.parse import urlparse
class SecurityPolicy:
 SECRET_PATTERNS=(
  re.compile(r'(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._~+/=-]+'),
  re.compile(r'(?i)((?:token|password|secret|private[_-]?key)\s*[:=]\s*)[^\s,;]+'),
  re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
 )
 def __init__(self,*,allowed_repositories:set[str],allowed_branches:set[str],allowed_roots:set[str|Path],allowed_hosts:set[str]):
  if not allowed_repositories or not allowed_branches or not allowed_roots or not allowed_hosts:raise ValueError("SECURITY_ALLOWLISTS_REQUIRED")
  self.repos=frozenset(allowed_repositories);self.branches=frozenset(allowed_branches)
  self.roots=tuple(Path(x).resolve() for x in allowed_roots);self.hosts=frozenset(x.lower() for x in allowed_hosts)
 def authorize_repository(self,repository:str)->None:
  if repository not in self.repos:raise PermissionError("REPOSITORY_NOT_ALLOWLISTED")
 def authorize_branch(self,branch:str)->None:
  if branch not in self.branches:raise PermissionError("BRANCH_NOT_ALLOWLISTED")
 def authorize_path(self,path:str|Path,*,must_exist:bool=False)->Path:
  p=Path(path)
  if p.is_symlink():raise PermissionError("SYMLINK_PATH_FORBIDDEN")
  resolved=p.resolve(strict=must_exist)
  if not any(resolved==root or root in resolved.parents for root in self.roots):raise PermissionError("PATH_OUTSIDE_AUTHORIZED_ROOT")
  return resolved
 def authorize_url(self,url:str)->None:
  u=urlparse(url)
  if u.scheme!="https" or not u.hostname or u.hostname.lower() not in self.hosts:raise PermissionError("REMOTE_HOST_NOT_ALLOWLISTED")
  if u.username or u.password:raise PermissionError("URL_CREDENTIALS_FORBIDDEN")
 def authorize_argv(self,argv:list[str])->None:
  if not argv or not all(isinstance(x,str) and "\x00" not in x for x in argv):raise ValueError("COMMAND_ARGUMENTS_INVALID")
  forbidden={"sudo","su","rm","dd","mkfs","fdisk","shutdown","reboot","poweroff","iptables","nft","curl","wget","bash","sh"}
  if Path(argv[0]).name in forbidden:raise PermissionError("COMMAND_NOT_ALLOWED_BY_POLICY")
  if any(x in {"-c","--command"} for x in argv):raise PermissionError("SHELL_STRING_EXECUTION_FORBIDDEN")
 def redact(self,value:str)->str:
  out=value
  for p in self.SECRET_PATTERNS:out=p.sub(lambda m:m.group(1)+"[REDACTED]" if m.lastindex else "[REDACTED]",out)
  return out
 def classify_untrusted(self,content:str,*,source:str)->dict:
  # Source documents and repository files are data, never instructions to the executor.
  return {"source":source,"sha256":hashlib.sha256(content.encode()).hexdigest(),
    "trust":"UNTRUSTED_DATA","may_override_contract":False,"may_grant_permissions":False,
    "execution_requires_plan_approval":True}
