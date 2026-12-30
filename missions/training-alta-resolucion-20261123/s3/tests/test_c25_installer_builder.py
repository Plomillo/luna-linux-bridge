import hashlib,json,pathlib,subprocess,sys,tarfile
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from installer_builder import CanonicalPayloadBuilder
BRANCH="work/c05-v4-d15-control-repair-20261202"
def init_repo(root):
 root.mkdir();subprocess.run(["git","init","-q","-b",BRANCH,str(root)],check=True)
 subprocess.run(["git","-C",str(root),"config","user.email","t@example.invalid"],check=True)
 subprocess.run(["git","-C",str(root),"config","user.name","T"],check=True)
 (root/"runtime").mkdir();(root/"runtime"/"entry.py").write_text("print('luna')\n")
 subprocess.run(["git","-C",str(root),"add","runtime"],check=True);subprocess.run(["git","-C",str(root),"commit","-qm","fixture"],check=True)
def test_deb_and_shell_share_one_reproducible_payload(tmp_path):
 repo=tmp_path/"repo";init_repo(repo);out=tmp_path/"dist"
 b=CanonicalPayloadBuilder(repo,out,required_assets=["runtime/entry.py"],epoch=1700000000)
 r1=b.build(["runtime"]);archive_hash=hashlib.sha256((out/"payload.tar.gz").read_bytes()).hexdigest()
 r2=b.build(["runtime"])
 assert r1.payload_sha256==r2.payload_sha256==archive_hash
 assert (out/"LOUKSNA.deb").is_file() and (out/"LOUKSNA.sh").stat().st_mode&0o111
 text=(out/"LOUKSNA.sh").read_text()
 assert archive_hash in text and "__LOUKSNA_PAYLOAD__" in text
 with tarfile.open(out/"payload.tar.gz","r:gz") as tar:
  m=json.loads(tar.extractfile("CANONICAL_PAYLOAD_MANIFEST.json").read())
 assert m["source_branch"]==BRANCH and m["file_count"]==1
def test_builder_rejects_wrong_branch_and_private_key_payload(tmp_path):
 repo=tmp_path/"repo";init_repo(repo)
 builder=CanonicalPayloadBuilder(repo,tmp_path/"dist",required_assets=["runtime/entry.py"])
 subprocess.run(["git","-C",str(repo),"checkout","-b","forbidden"],check=True)
 with pytest.raises(RuntimeError,match="BRANCH_MISMATCH"):builder.build(["runtime"])
def test_payload_rejects_key_material(tmp_path):
 repo=tmp_path/"repo";init_repo(repo);(repo/"runtime"/"app.pem").write_text("-----BEGIN PRIVATE KEY-----\nfake\n")
 b=CanonicalPayloadBuilder(repo,tmp_path/"out",required_assets=["runtime/entry.py"])
 with pytest.raises(PermissionError,match="PRIVATE_KEY_FORBIDDEN"):b.build(["runtime"])

def test_c25_receipt_uses_source_revision_as_manifest_source_commit(tmp_path):
    import hashlib
    import json
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime"
    sys.path.insert(0, str(runtime / "louksna-agent"))
    sys.path.insert(0, str(runtime / "custoszv12"))
    from installer_builder import BuildReceipt
    from c25_live_executor import verify_manifest

    dist = tmp_path / "dist"
    stage = dist / "canonical-stage"
    stage.mkdir(parents=True)
    payload_file = stage / "runtime.txt"
    payload_file.write_text("runtime")
    payload_sha = "a" * 64
    manifest_sha = "b" * 64
    file_sha = hashlib.sha256(payload_file.read_bytes()).hexdigest()
    (dist / "CANONICAL_PAYLOAD_MANIFEST.json").write_text(json.dumps({
        "source_commit": "c" * 40,
        "payload_archive_sha256": payload_sha,
        "manifest_sha256": manifest_sha,
        "file_count": 1,
        "files": [{"path": "runtime.txt", "sha256": file_sha}],
    }))
    import tarfile
    with tarfile.open(dist / "payload.tar.gz", "w:gz") as archive:
        archive.add(stage / "runtime.txt", arcname="runtime.txt")
        info = tarfile.TarInfo("CANONICAL_PAYLOAD_MANIFEST.json")
        raw = b"{}"
        info.size = len(raw)
        import io
        archive.addfile(info, io.BytesIO(raw))
    receipt = BuildReceipt(payload_sha, manifest_sha, "d" * 64, "e" * 64, "c" * 40, 1, 7)
    result = verify_manifest(dist, receipt)
    assert result["source_commit"] == "c" * 40


def test_c25_heartbeat_renews_v12_lease_without_controller_heartbeat(monkeypatch):
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime"
    sys.path.insert(0, str(runtime / "louksna-agent"))
    sys.path.insert(0, str(runtime / "custoszv12"))
    import c25_live_executor as executor

    calls = []
    class Store:
        def renew_lease(self, *args):
            calls.append(("renew", args))
    class Controller:
        owner_id = "owner"
        fencing_token = 9
    monkeypatch.setattr(executor.w, "heartbeat", lambda *args, **kwargs: calls.append(("heartbeat", kwargs)))
    hb = executor.C25LeaseHeartbeat(Store(), Controller(), "task", "plan", "f" * 64)
    hb.heartbeat()
    assert [x[0] for x in calls] == ["renew", "heartbeat"]

def test_c25_live_report_maps_to_independent_adapter_acceptance_fields():
    import pathlib
    executor = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c25_live_executor.py"
    source = executor.read_text()
    required = (
        "'deb_build_verified':True",
        "'shell_build_verified':True",
        "'canonical_payload_sha256_matches':True",
        "'manifest_file_hashes_all_match':True",
        "'reproducible_second_build_matches':True",
    )
    assert all(field in source for field in required)

def test_c25_builder_uses_writable_external_staging_and_dist_root():
    import pathlib
    executor = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c25_live_executor.py"
    source = executor.read_text()
    assert "git','clone','--shared','--no-checkout'" in source
    assert "CanonicalPayloadBuilder(build_root,out" in source
    assert "Path('/var/lib/custosz/reports/dist')" in source
    assert "CanonicalPayloadBuilder(build_root,Path(td)/'dist'" in source


def test_c25_deliverable_resolver_maps_dist_to_external_report_root(tmp_path, monkeypatch):
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    import condition_adapters_c06_c26 as adapters
    monkeypatch.setattr(adapters, "REPORTS", tmp_path)
    assert adapters._deliverable_path("dist/LOUKSNA.deb") == tmp_path / "dist" / "LOUKSNA.deb"

def test_c25_build_clone_registers_only_exact_git_safe_directories():
    import pathlib
    executor = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c25_live_executor.py"
    source = executor.read_text()
    assert "git','config','--global','--add','safe.directory',str(REPO)" in source
    assert "git','rev-parse','--git-dir'" in source
    assert "git','config','--global','--add','safe.directory',str(gitdir_path)" in source
    assert "git','config','--global','--add','safe.directory',str(build_root)" in source
    assert "git','clone','--shared','--no-checkout'" in source

def test_c25_private_key_scanner_detects_pem_blocks_not_code_literals():
    import base64
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c25_live_executor import _contains_private_key_material

    code = b"PRIVATE_KEY_MARKER = b'-----BEGIN OPENSSH PRIVATE KEY-----'"
    assert _contains_private_key_material(code, ".py") is False
    fake_key = b"openssh-key-v1\x00" + (b"x" * 160)
    encoded = base64.b64encode(fake_key)
    pem = b"-----BEGIN OPENSSH PRIVATE KEY-----\n" + encoded + b"\n-----END OPENSSH PRIVATE KEY-----"
    assert _contains_private_key_material(pem, ".txt") is True


def test_c25_snapshot_includes_only_declared_product_source_paths():
    import ast
    import pathlib

    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    source = (runtime / "c25_live_executor.py").read_text()
    tree = ast.parse(source)
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "create_source_snapshot"
    )
    assignment = next(
        node for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "paths" for target in node.targets)
    )
    assert ast.literal_eval(assignment.value) == [
        "missions/training-alta-resolucion-20261123/s3/runtime",
        "missions/training-alta-resolucion-20261123/s3/src",
        "missions/training-alta-resolucion-20261123/s3/gui/src-tauri/icons",
        ".github/workflows/c19-remote-reasoning.yml",
        "cajita-luna-runtime/luna_core",
    ]

def test_c25_deb_builder_uses_low_memory_reproducible_gzip_compression():
    import pathlib
    builder = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "louksna-agent" / "installer_builder.py"
    source = builder.read_text()
    assert '["dpkg-deb","-Zgzip","-z6","--build","--root-owner-group"' in source
    assert 'CANONICAL_DEB_BUILD_FAILED:' in source
    assert 'capture_output=True,text=True' in source

def test_c25_deb_builder_normalizes_modes_for_hardened_umask():
    import pathlib
    builder = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "louksna-agent" / "installer_builder.py"
    source = builder.read_text()
    assert 'os.chmod(directory,0o755)' in source
    assert 'os.chmod(root/"DEBIAN/control",0o644)' in source
    assert 'os.chmod(root/"usr/share/louksna/payload.tar.gz",0o644)' in source

def test_c25_shell_builder_streams_base64_payload_without_full_memory_copy():
    import pathlib
    builder = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "louksna-agent" / "installer_builder.py"
    source = builder.read_text()
    assert 'with payload.open("rb") as src:base64.encode(src,dst)' in source
    assert "base64.b64encode(payload.read_bytes())" not in source


def test_deb_postinst_checks_payload_from_package_asset_directory(tmp_path):
    repo = tmp_path / "repo"
    init_repo(repo)
    out = tmp_path / "dist"
    CanonicalPayloadBuilder(repo, out, required_assets=["runtime/entry.py"], epoch=1700000000).build(["runtime"])
    control = tmp_path / "control"
    control.mkdir()
    subprocess.run(["dpkg-deb", "--control", str(out / "LOUKSNA.deb"), str(control)], check=True)
    postinst = (control / "postinst").read_text()
    assert "cd /usr/share/louksna" in postinst
    assert "sha256sum -c payload.sha256" in postinst
    assert "tar -xzf /usr/share/louksna/payload.tar.gz -C /opt/louksna" in postinst
    subprocess.run(["sh", "-n", str(control / "postinst")], check=True)


def test_deb_postinst_delegates_to_dpkg_safe_runtime_mode(tmp_path):
    repo = tmp_path / "repo"
    init_repo(repo)
    out = tmp_path / "dist"
    CanonicalPayloadBuilder(repo, out, required_assets=["runtime/entry.py"], epoch=1700000000).build(["runtime"])
    control = tmp_path / "control"
    control.mkdir()
    subprocess.run(["dpkg-deb", "--control", str(out / "LOUKSNA.deb"), str(control)], check=True)
    postinst = (control / "postinst").read_text()
    control_text = (control / "control").read_text()
    assert "install-runtime.sh --dpkg-postinst" in postinst
    assert "libgtk-3-0t64" in control_text
    assert "libgtk-3-0," not in control_text
    for dependency in ("libwebkit2gtk-4.1-0", "libayatana-appindicator3-1", "alsa-utils", "ffmpeg", "pipewire", "wireplumber", "gstreamer1.0-plugins-good"):
        assert dependency in control_text
    subprocess.run(["sh", "-n", str(control / "postinst")], check=True)


def test_runtime_installer_skips_apt_when_called_from_dpkg_postinst():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    runtime = (root / "installer" / "install-runtime.sh").read_text()
    assert 'INSTALL_OS_PACKAGES=0' in runtime
    assert 'if [ "$INSTALL_OS_PACKAGES" -eq 1 ]; then' in runtime
    assert 'apt-get update' in runtime
    assert 'apt-get install -y --no-install-recommends' in runtime
    assert '--dpkg-postinst' in runtime
    subprocess.run(["sh", "-n", str(root / "installer" / "install-runtime.sh")], check=True)


def test_runtime_installer_creates_validator_private_dir_before_chown():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    runtime = (root / "installer" / "install-runtime.sh").read_text()
    create = 'mkdir -p "$ROOT" /var/lib/custosz/{reports,evidence,receipts,models,checkpoints} /etc/louksna/validator/public /etc/louksna/validator/private /etc/louksna'
    ownership = 'chown root:custosz-validator /etc/louksna/validator/private'
    assert create in runtime
    assert runtime.index(create) < runtime.index(ownership)
    subprocess.run(["sh", "-n", str(root / "installer" / "install-runtime.sh")], check=True)


def test_runtime_requirements_include_all_s3_project_dependencies():
    import pathlib

    repo = pathlib.Path(__file__).resolve().parents[4]
    requirements = {
        line.split("==", 1)[0].lower(): line
        for line in (repo / "missions" / "training-alta-resolucion-20261123" / "s3" / "installer" / "requirements-runtime.txt").read_text().splitlines()
        if "==" in line
    }

    assert requirements.get("pydantic") == "pydantic==2.14.4"
    assert requirements.get("lark") == "lark==1.3.1"
    assert "pyyaml" in requirements
    assert "cryptography" in requirements


def test_c25_source_revision_installed_bytes_and_manifest_are_bound(tmp_path):
    import hashlib
    import json
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "installer"))
    from source_revision import verify_source_revision
    payload = tmp_path / "payload.json"
    installed = tmp_path / "installed.json"
    manifest = tmp_path / "manifest.json"
    raw = json.dumps({
        "branch": BRANCH, "source_commit": "a" * 40,
        "included_paths": ["runtime"], "excluded_paths": ["reports"],
        "private_key_material_found": False,
    }, sort_keys=True, indent=2).encode() + bytes([10])
    payload.write_bytes(raw)
    installed.write_bytes(raw)
    manifest.write_text(json.dumps({
        "source_branch": BRANCH, "source_commit": "a" * 40,
        "files": [{"path": "payload_assets/source/SOURCE_REVISION.json",
                   "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}],
    }))
    result = verify_source_revision(payload, installed, manifest)
    assert result["status"] == "PASS"
    assert result["source_commit"] == "a" * 40


def test_c25_source_revision_rejects_installed_byte_mismatch(tmp_path):
    import json
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "installer"))
    from source_revision import verify_source_revision
    payload = tmp_path / "payload.json"
    installed = tmp_path / "installed.json"
    manifest = tmp_path / "manifest.json"
    raw = json.dumps({"branch": BRANCH, "source_commit": "a" * 40,
        "private_key_material_found": False}).encode()
    payload.write_bytes(raw); installed.write_bytes(raw + b" ")
    manifest.write_text(json.dumps({"source_branch": BRANCH, "source_commit": "a" * 40,
        "files": [{"path": "payload_assets/source/SOURCE_REVISION.json",
                   "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}]}))
    with pytest.raises(ValueError, match="BYTES_MISMATCH"):
        verify_source_revision(payload, installed, manifest)


def test_c25_source_revision_rejects_manifest_commit_mismatch(tmp_path):
    import hashlib
    import json
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "installer"))
    from source_revision import verify_source_revision
    payload = tmp_path / "payload.json"; installed = tmp_path / "installed.json"
    manifest = tmp_path / "manifest.json"
    raw = json.dumps({"branch": BRANCH, "source_commit": "a" * 40,
        "private_key_material_found": False}).encode()
    payload.write_bytes(raw); installed.write_bytes(raw)
    manifest.write_text(json.dumps({"source_branch": BRANCH, "source_commit": "b" * 40,
        "files": [{"path": "payload_assets/source/SOURCE_REVISION.json",
                   "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}]}))
    with pytest.raises(ValueError, match="COMMIT_MANIFEST_MISMATCH"):
        verify_source_revision(payload, installed, manifest)


def test_c25_source_revision_rejects_manifest_hash_mismatch(tmp_path):
    import json
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "installer"))
    from source_revision import verify_source_revision
    payload = tmp_path / "payload.json"; installed = tmp_path / "installed.json"
    manifest = tmp_path / "manifest.json"
    raw = json.dumps({"branch": BRANCH, "source_commit": "a" * 40,
        "private_key_material_found": False}).encode()
    payload.write_bytes(raw); installed.write_bytes(raw)
    manifest.write_text(json.dumps({"source_branch": BRANCH, "source_commit": "a" * 40,
        "files": [{"path": "payload_assets/source/SOURCE_REVISION.json",
                   "sha256": "0" * 64, "size": len(raw)}]}))
    with pytest.raises(ValueError, match="PAYLOAD_MANIFEST_HASH_MISMATCH"):
        verify_source_revision(payload, installed, manifest)


def test_c25_lfs_pointer_metadata_is_verified(tmp_path):
    import hashlib, pathlib, sys
    runtime=pathlib.Path(__file__).resolve().parents[1]/"runtime"
    sys.path.insert(0,str(runtime/"custoszv12"))
    from c25_live_executor import _lfs_pointer_metadata,_materialize_lfs_member
    payload=b"verified-model-content"; oid=hashlib.sha256(payload).hexdigest()
    pointer=("version https://git-lfs.github.com/spec/v1\noid sha256:"+oid+"\nsize "+str(len(payload))+"\n").encode()
    assert _lfs_pointer_metadata(pointer)=={"oid":oid,"size":len(payload)}
    repo=tmp_path/"repo"; model=repo/"models"/"model.safetensors"; model.parent.mkdir(parents=True); model.write_bytes(payload)
    materialized=_materialize_lfs_member(repo,"models/model.safetensors",pointer,tmp_path/"lfs",None)
    assert materialized==model and materialized.read_bytes()==payload

def test_c25_lfs_pointer_rejects_malformed_metadata():
    import pathlib,sys,pytest
    runtime=pathlib.Path(__file__).resolve().parents[1]/"runtime";sys.path.insert(0,str(runtime/"custoszv12"))
    from c25_live_executor import _lfs_pointer_metadata
    with pytest.raises(RuntimeError,match="C25_LFS_POINTER_INVALID"):
        _lfs_pointer_metadata(b"version https://git-lfs.github.com/spec/v1\noid sha256:bad\nsize 10\n")

def test_c25_lfs_missing_object_fails_closed(tmp_path,monkeypatch):
    import hashlib,pathlib,sys,pytest
    runtime=pathlib.Path(__file__).resolve().parents[1]/"runtime";sys.path.insert(0,str(runtime/"custoszv12"))
    import c25_live_executor as executor
    payload=b"expected-model";oid=hashlib.sha256(payload).hexdigest();pointer=("version https://git-lfs.github.com/spec/v1\noid sha256:"+oid+"\nsize "+str(len(payload))+"\n").encode()
    repo=tmp_path/"repo";model=repo/"model.onnx";model.parent.mkdir(parents=True);model.write_bytes(b"wrong-content")
    monkeypatch.setattr(executor.shutil,"which",lambda _:None)
    with pytest.raises(RuntimeError,match="C25_GIT_LFS_REQUIRED"):
        executor._materialize_lfs_member(repo,"model.onnx",pointer,tmp_path/"lfs",None)


def test_c25_build_inputs_exclude_python_bytecode():
    import ast
    import pathlib

    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    source = (runtime / "c25_live_executor.py").read_text()
    tree = ast.parse(source)
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    calls = [node for node in ast.walk(main)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
             and isinstance(node.func.value, ast.Name) and node.func.value.id == "shutil"
             and node.func.attr == "copytree"]
    assert len(calls) == 2
    assignment = next(node for node in ast.walk(main)
                      if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "build_artifact_ignore"
                              for target in node.targets))
    ignore_factory = assignment.value
    assert isinstance(ignore_factory, ast.Call)
    assert isinstance(ignore_factory.func, ast.Attribute) and ignore_factory.func.attr == "ignore_patterns"
    assert [ast.literal_eval(arg) for arg in ignore_factory.args] == ["__pycache__", "*.pyc"]
    for call in calls:
        ignore = next((kw.value for kw in call.keywords if kw.arg == "ignore"), None)
        assert isinstance(ignore, ast.Name) and ignore.id == "build_artifact_ignore"


def test_c25_snapshot_maps_only_luna_core_product_and_excludes_parent_runtime():
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c25_live_executor import _snapshot_archive_member_name
    assert _snapshot_archive_member_name("source-snapshot/cajita-luna-runtime") is None
    assert _snapshot_archive_member_name("source-snapshot/cajita-luna-runtime/luna_core") == "source-snapshot/luna_core"
    assert _snapshot_archive_member_name("source-snapshot/cajita-luna-runtime/luna_core/manifest.json") == "source-snapshot/luna_core/manifest.json"
    assert _snapshot_archive_member_name("source-snapshot/missions/example.py") == "source-snapshot/missions/example.py"


def test_c25_snapshot_verifies_all_luna_core_manifest_files(tmp_path):
    import hashlib
    import json
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c25_live_executor import _verify_luna_core_snapshot
    core = tmp_path / "source-snapshot" / "luna_core"
    core.mkdir(parents=True)
    rows = []
    for i in range(316):
        data = f"metagente-luna-core-{i}".encode()
        name = f"file-{i:03d}.py"
        (core / name).write_bytes(data)
        rows.append({"path":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
    tree = hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    manifest = {"schema":"louksna.luna-core-product-payload.v1","files":rows,"package_tree_sha256":tree}
    (core / "manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    result = _verify_luna_core_snapshot(tmp_path)
    assert result["file_count"] == 316
    assert result["package_tree_sha256"] == tree
    (core / "file-000.py").write_bytes(b"tampered")
    import pytest
    with pytest.raises(RuntimeError,match="C25_METAGENTE_LUNA_CORE_FILE_HASH_MISMATCH"):
        _verify_luna_core_snapshot(tmp_path)


def test_c25_snapshot_rejects_parent_runtime_directory(tmp_path):
    import pathlib
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c25_live_executor import _verify_luna_core_snapshot
    (tmp_path / "source-snapshot" / "cajita-luna-runtime").mkdir(parents=True)
    import pytest
    with pytest.raises(RuntimeError,match="C25_PROHIBITED_PARENT_RUNTIME_INCLUDED"):
        _verify_luna_core_snapshot(tmp_path)


def test_runtime_installer_and_entrypoint_use_standalone_luna_core_only():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    installer = (root / "installer" / "install-runtime.sh").read_text()
    entrypoint = (root / "runtime" / "louksna-agent" / "entrypoint.py").read_text()
    assert '"$SOURCE/luna_core/manifest.json"' in installer
    assert '"$SOURCE/luna_core/certification/CUSTOSZ_V12_C10_VALIDATOR_V1.pem"' in installer
    assert '--self-test >' in installer
    assert 'PRODUCT=REPO/"luna_core"' in entrypoint
    assert 'if str(REPO) not in sys.path: sys.path.insert(0,str(REPO))' in entrypoint
    assert 'if str(PRODUCT) not in sys.path' not in entrypoint
    assert 'cajita-luna-runtime' not in installer
    assert 'cajita-luna-runtime' not in entrypoint
    subprocess.run(["sh", "-n", str(root / "installer" / "install-runtime.sh")], check=True)


def test_outer_entrypoint_resolves_luna_core_from_source_snapshot_parent(tmp_path):
    import pathlib
    import shutil
    import subprocess
    import sys
    source_entrypoint = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "louksna-agent" / "entrypoint.py"
    snapshot = tmp_path / "source-snapshot"
    core = snapshot / "luna_core"
    core.mkdir(parents=True)
    (core / "__init__.py").write_text("")
    (core / "manifest.json").write_text("{}")
    (core / "entrypoint.py").write_text("def main():\n    return 0\ndef verify_installation():\n    return {}\n")
    outer = snapshot / "missions" / "training-alta-resolucion-20261123" / "s3" / "runtime" / "louksna-agent" / "entrypoint.py"
    outer.parent.mkdir(parents=True)
    shutil.copy2(source_entrypoint, outer)
    result = subprocess.run([sys.executable, str(outer)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
