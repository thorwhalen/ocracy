"""Tests for credential resolution and the link-bearing guidance."""

import pytest

from ocracy.credentials import (
    CREDENTIAL_GUIDANCE,
    MissingCredentialError,
    credential_help,
    resolve_credential,
)


def test_explicit_api_key_wins():
    assert resolve_credential("ocr-space", api_key="explicit") == "explicit"


def test_env_var_resolution(monkeypatch):
    monkeypatch.setenv("OCR_SPACE_API_KEY", "from-env")
    assert resolve_credential("ocr-space") == "from-env"


def test_missing_required_raises_with_link(monkeypatch):
    monkeypatch.delenv("OCR_SPACE_API_KEY", raising=False)
    monkeypatch.delenv("MATHPIX_APP_KEY", raising=False)
    with pytest.raises(MissingCredentialError) as ei:
        resolve_credential("mathpix")
    msg = str(ei.value)
    assert "MATHPIX_APP_KEY" in msg
    assert CREDENTIAL_GUIDANCE["mathpix"]["get_key_url"] in msg


def test_not_required_returns_none(monkeypatch):
    monkeypatch.delenv("OCR_SPACE_API_KEY", raising=False)
    assert resolve_credential("ocr-space", required=False) is None


def test_credential_help_has_link_for_known_providers():
    for provider, g in CREDENTIAL_GUIDANCE.items():
        help_str = credential_help(provider)
        assert g["get_key_url"] in help_str
    assert credential_help("unknown-provider") == ""


# --- declared credentials (the ocracy.credentials.v1 entry-point contract) ------


def _install_fake_dist(tmp_path, monkeypatch, module_source, target="fake_creds:ROWS"):
    import importlib
    import sys

    from ocracy.kit.credentials import CREDENTIALS_ENTRY_POINT_GROUP

    site = tmp_path / "site"
    info = site / "fakecreds-0.1.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: fakecreds\nVersion: 0.1\n")
    (info / "entry_points.txt").write_text(
        f"[{CREDENTIALS_ENTRY_POINT_GROUP}]\nfakecreds = {target}\n"
    )
    (site / "fake_creds.py").write_text(module_source)
    monkeypatch.syspath_prepend(str(site))
    sys.modules.pop("fake_creds", None)
    importlib.invalidate_caches()


def _fake_rows(rows, problems):
    return [r for r in rows if r["package"] == "fakecreds"], [
        p for p in problems if p.startswith("fakecreds")
    ]


def test_read_declared_credentials_reads_lists_and_callables(tmp_path, monkeypatch):
    from ocracy.kit.credentials import read_declared_credentials

    _install_fake_dist(
        tmp_path,
        monkeypatch,
        "def ROWS():\n    return [{'provider': 'acme', 'env_vars': 'ACME_KEY', 'cost': 'cheap'}]\n",
    )
    rows, problems = _fake_rows(*read_declared_credentials())
    assert rows == [
        {"provider": "acme", "env_vars": ["ACME_KEY"], "cost": "cheap", "package": "fakecreds"}
    ]
    assert problems == []


def test_a_broken_declaration_is_a_problem_not_an_exception(tmp_path, monkeypatch):
    from ocracy.kit.credentials import read_declared_credentials

    _install_fake_dist(tmp_path, monkeypatch, "ROWS = [{'provider': 'acme'}]\n")
    rows, problems = _fake_rows(*read_declared_credentials())
    assert rows == [] and problems and "ValueError" in problems[0]


def test_ocracy_declares_its_own_credentials_from_its_tables():
    from ocracy.credentials import (
        CREDENTIAL_GUIDANCE,
        PROVIDER_ENV_VARS,
        declared_credentials,
    )
    from ocracy.kit.credentials import normalize_credential_row

    rows = declared_credentials()
    assert {r["provider"] for r in rows} == set(PROVIDER_ENV_VARS)
    for row in rows:
        assert normalize_credential_row(row) == row
        assert row["env_vars"] == list(dict.fromkeys(PROVIDER_ENV_VARS[row["provider"]]))
        url = (CREDENTIAL_GUIDANCE.get(row["provider"]) or {}).get("get_key_url")
        assert row.get("get_key_url") == url


def test_credential_rows_skips_providers_with_no_env_var_and_dedupes():
    from ocracy.kit.credentials import credential_rows

    assert credential_rows({"a": ["A", "A", "B"], "b": None, "c": []}) == [
        {"provider": "a", "env_vars": ["A", "B"]}
    ]


@pytest.mark.parametrize(
    "row",
    [
        "not a mapping",
        {"env_vars": ["A"]},
        {"provider": "p", "env_vars": []},
        {"provider": "p", "env_vars": ["A", ""]},
        {"provider": "p", "env_vars": ["A"], "note": 3},
        {"provider": "p", "env_vars": ["A"], "note": 0},
        {"provider": "p", "env_vars": ["A"], "cost": False},
        {"provider": "p", "env_vars": ["A"], "also_requires": [""]},
        {"provider": "p", "env_vars": ["A"], "also_requires": 3},
    ],
)
def test_normalize_refuses_malformed_rows(row):
    from ocracy.kit.credentials import normalize_credential_row

    with pytest.raises(ValueError):
        normalize_credential_row(row)


def test_declared_rows_carry_the_variables_a_provider_needs_together():
    from ocracy.credentials import declared_credentials

    rows = {r["provider"]: r for r in declared_credentials()}
    assert rows["mathpix"]["also_requires"] == ["MATHPIX_APP_ID"]
    assert rows["aws-textract"]["also_requires"] == ["AWS_SECRET_ACCESS_KEY"]
    assert rows["azure-document-intelligence"]["also_requires"] == [
        "AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT"
    ]
    assert "also_requires" not in rows["openai"]


def test_also_requires_is_normalized_and_an_older_reader_may_drop_it():
    from ocracy.kit.credentials import normalize_credential_row

    row = {"provider": "p", "env_vars": "A", "also_requires": "B"}
    assert normalize_credential_row(row)["also_requires"] == ["B"]
    assert "also_requires" not in normalize_credential_row(
        {"provider": "p", "env_vars": "A", "also_requires": []}
    )


@pytest.mark.parametrize("empty", [None, "", [], (), set()])
def test_an_empty_also_requires_is_absent(empty):
    from ocracy.kit.credentials import normalize_credential_row

    row = normalize_credential_row(
        {"provider": "p", "env_vars": "A", "also_requires": empty}
    )
    assert "also_requires" not in row


def test_also_requires_accepts_a_tuple_and_dedupes():
    from ocracy.kit.credentials import normalize_credential_row

    row = {"provider": "p", "env_vars": "A", "also_requires": ("B", "B", "C")}
    assert normalize_credential_row(row)["also_requires"] == ["B", "C"]


# --- references and the Keychain store (thorwhalen/ocracy#36) ---------------------

from types import SimpleNamespace as _NS

from ocracy.kit import KeychainStore, resolve_reference
from ocracy.kit.credentials import keychain_get


def _fake_security(items):
    """A fake ``security`` runner: ``items`` maps (service, account) -> secret."""
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        service = cmd[cmd.index("-s") + 1]
        account = cmd[cmd.index("-a") + 1] if "-a" in cmd else None
        if (service, account) in items:
            return _NS(returncode=0, stdout=items[(service, account)] + "\n")
        return _NS(returncode=44, stdout="")

    run.calls = calls
    return run


def test_reference_schemes(monkeypatch, tmp_path):
    monkeypatch.setenv("REF_TEST_VAR", "from-env")
    secret = tmp_path / "token"
    secret.write_text("from-file\nsecond line ignored\n")
    assert resolve_reference("env:REF_TEST_VAR") == "from-env"
    assert resolve_reference(f"file:{secret}") == "from-file"
    assert resolve_reference("a-literal") == "a-literal"
    assert resolve_reference("https://example.com/x") == "https://example.com/x"  # not a scheme


def test_keychain_reference_runs_the_real_scheme_with_a_faked_runner(monkeypatch):
    import subprocess
    import sys

    run = _fake_security({("svc", None): "kc1", ("svc", "me"): "kc2"})
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", run)
    assert resolve_reference("keychain:svc") == "kc1"
    assert resolve_reference("keychain:svc/me") == "kc2"
    assert run.calls[-1][-5:] == ["-a", "me", "-s", "svc", "-w"]
    with pytest.raises(MissingCredentialError, match="account 'you'"):
        resolve_reference("keychain:svc/you")


def test_a_keychain_reference_with_no_service_is_the_callers_error_and_never_asks(monkeypatch):
    import subprocess
    import sys

    run = _fake_security({})
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", run)

    class Mine(Exception):
        pass

    for ref in ("keychain:", "keychain:/acct"):
        with pytest.raises(Mine, match="no service name"):
            resolve_reference(ref, error=Mine)
        assert resolve_reference(ref, required=False) is None
    assert not run.calls


def test_keychain_is_never_asked_off_macos(monkeypatch):
    import subprocess
    import sys

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("ran"))
    assert resolve_reference("keychain:svc", required=False) is None


def test_an_empty_keychain_service_is_refused_not_a_wildcard():
    run = _fake_security({})
    for ref in ("keychain:", "keychain:/me"):
        with pytest.raises(ValueError, match="service"):
            resolve_reference(ref, schemes={"keychain": lambda rest: (
                keychain_get(rest.partition("/")[0], run=run), "x")})
    with pytest.raises(ValueError):
        KeychainStore("", run=run)[""]
    assert run.calls == []


def test_a_near_miss_scheme_is_refused_and_literal_escapes():
    for ref in ("ENV:HOME", " env:HOME", "File:/x"):
        with pytest.raises(MissingCredentialError, match="looks like a reference scheme"):
            resolve_reference(ref)
    assert resolve_reference("literal:env:not-a-ref") == "env:not-a-ref"


def test_an_unreadable_or_binary_file_is_a_clean_miss(tmp_path):
    binary = tmp_path / "bin"
    binary.write_bytes(b"\xff\xfe\x00 HUNTER2")
    assert resolve_reference(f"file:{binary}", required=False) is None
    assert resolve_reference(f"file:{tmp_path}", required=False) is None  # a directory
    with pytest.raises(MissingCredentialError) as caught:
        resolve_reference(f"file:{binary}")
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert "HUNTER2" not in str(caught.value)


def test_missing_reference_raises_naming_where_it_looked(monkeypatch, tmp_path):
    monkeypatch.delenv("REF_TEST_ABSENT", raising=False)
    with pytest.raises(MissingCredentialError, match="REF_TEST_ABSENT"):
        resolve_reference("env:REF_TEST_ABSENT", what="topic")
    with pytest.raises(MissingCredentialError, match="nothing.json"):
        resolve_reference(f"file:{tmp_path}/nothing.json")
    (tmp_path / "empty").write_text("")
    assert resolve_reference(f"file:{tmp_path}/empty", required=False) is None
    assert resolve_reference("", required=False) is None
    assert resolve_reference(None, required=False) is None
    with pytest.raises(MissingCredentialError, match="no reference"):
        resolve_reference(None)


def test_custom_error_type():
    with pytest.raises(KeyError):
        resolve_reference("env:REF_TEST_ABSENT", error=KeyError)


def test_keychain_get_degrades_to_none():
    def no_security(cmd, **kw):
        raise FileNotFoundError("security")

    assert keychain_get("svc", run=no_security) is None
    assert keychain_get("svc", run=_fake_security({})) is None


def test_keychain_store_finds_a_key_stored_under_the_env_var_name(monkeypatch):
    monkeypatch.delenv("OCR_SPACE_API_KEY", raising=False)
    run = _fake_security({("ocracy-OCR_SPACE_API_KEY", None): "kc-key"})
    store = KeychainStore("ocracy-", run=run)
    assert resolve_credential("ocr-space", store=store) == "kc-key"
    assert "OCR_SPACE_API_KEY" in store and "NOPE" not in store
    with pytest.raises(KeyError):
        store["NOPE"]


def test_keychain_store_with_an_account():
    run = _fake_security({("svc-K", "me"): "v"})
    assert KeychainStore("svc-", account="me", run=run)["K"] == "v"
    assert KeychainStore("svc-", run=run).get("K") is None
