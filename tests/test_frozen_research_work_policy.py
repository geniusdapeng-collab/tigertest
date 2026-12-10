"""Frozen research policy binding for archived Tiger test runs."""
import pytest

from trading_system import agent_runtime as runtime
from trading_system.agent_evidence import EvidenceInvalid, digest, file_ref, json_bytes
from trading_system.research_work import research_work_policy, validate_research_work_policy

PATH = "trading_system/research_work.py"
# Source SHA-256 / emitted non-v4 research_work SHA-256, in chronological order.
RELEASES = [
    ("7e35c0b49dabccc82130cf73c583bb7d9efbda35e5ce19699bc3190bb803b12d", "e166482a52f2ce0e59763bb0d857179daf5b7e9aba764ba2845ae75da8a0f6f8"),
    ("7ba1004f1de9b6487c6dd385cddbecddad772b1e74b17af740d8c4e3ee4cde92", "abf9393935f90b1fd9b83b013bc911fd4a3b5c7b70cac0a5d0305282e083f5e4"),
    ("38ec2157833540dadf493689c5356573c2894dc2b8b98624f9fc91722caa877c", "d5efc49e14571280af643cf15f306ee4fe46803b072b8ebe3edc6c9a34821f04"),
    ("0cfd241dd3cd9d68d8131af522a039b1f9b8788b4df085ff28cd8e2f2c406668", "7d2a1388a9f6c58227a35773900f24c09b616f82168c089f46a82937db6903b1"),
    ("32631d791d7631e63bef29138b307b75c1cbbcfbc5a5171cd23aca6bea62fcd6", "7d2a1388a9f6c58227a35773900f24c09b616f82168c089f46a82937db6903b1"),
]
V4_POLICY_HASH = "45d5b47052b585d7260980dd4af9c8b0937b6d683e088b99117050ebeaa6f72a"


@pytest.fixture(scope="module")
def inventory():
    return runtime.source_inventory(runtime.SOURCE_ROOT)


@pytest.mark.parametrize("source_hash,policy_hash", RELEASES)
def test_each_archived_source_selects_its_exact_emitted_policy(inventory, source_hash, policy_hash):
    refs = [dict(ref, sha256=source_hash) if ref["path"] == PATH else ref for ref in inventory]
    policy = runtime.source_research_work_policy(refs, runtime.INTELLIGENCE_PROFILE)
    assert digest(json_bytes(policy)) == policy_hash
    assert validate_research_work_policy(policy) == policy


def test_current_source_selects_v4_only_for_the_v4_profile(inventory):
    current = runtime.source_research_work_policy(
        inventory, runtime.CURRENT_TECH_INTELLIGENCE_PROFILE, runtime.SOURCE_ROOT)
    assert digest(json_bytes(current)) == V4_POLICY_HASH
    assert validate_research_work_policy(current) == current
    assert runtime.source_research_work_policy(
        inventory, runtime.INTELLIGENCE_PROFILE, runtime.SOURCE_ROOT) == research_work_policy()


def test_old_or_unknown_source_cannot_be_upgraded_to_v4(inventory, tmp_path):
    old = [dict(ref, sha256=RELEASES[0][0]) if ref["path"] == PATH else ref for ref in inventory]
    with pytest.raises(EvidenceInvalid, match="policy is unknown"):
        runtime.source_research_work_policy(old, runtime.CURRENT_TECH_INTELLIGENCE_PROFILE)
    assert runtime.source_research_work_policy([], runtime.INTELLIGENCE_PROFILE) is None
    assert runtime.source_research_work_policy(inventory, runtime.PROFILE) is None
    source = tmp_path / PATH
    source.parent.mkdir()
    source.write_text("# Unrecognized source file\n")
    actual = file_ref(tmp_path, PATH, "application/source")
    refs = [actual if ref["path"] == PATH else ref for ref in inventory]
    with pytest.raises(EvidenceInvalid, match="policy is unknown"):
        runtime.source_research_work_policy(refs, runtime.INTELLIGENCE_PROFILE, tmp_path)
