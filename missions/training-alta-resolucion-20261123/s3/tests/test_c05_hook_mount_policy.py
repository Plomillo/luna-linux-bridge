from pathlib import Path


def test_restricted_container_keeps_tmp_noexec_and_mounts_only_dedicated_hook_tmpfs_exec():
    from metagente_luna_s4 import runner

    mounts = [
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--tmpfs", "/run/c05-hooks:rw,exec,nosuid,nodev,size=4m",
    ]
    assert runner._docker_tmpfs_mount_args() == mounts
    source = (Path(__file__).parents[1] / "src" / "metagente_luna_s4" / "runner.py").read_text()
    assert '"--env", "C05_HOOK_TMP=/run/c05-hooks"' in source
    assert '"hook_tmpfs_exec_only": sandbox_image is not None' in source


def test_recovery_executor_and_independent_oracle_use_explicit_hook_tmp_environment():
    root = Path(__file__).parents[1] / "src" / "metagente_luna_s3"
    for filename in ("d10_recover_exec.py", "d10_recover_oracle.py"):
        source = (root / filename).read_text(encoding="utf-8")
        assert "os.environ.get(\"C05_HOOK_TMP\", \"/dev/shm\")" in source
        assert "/dev/shm" in source
