"""One credential chain for every facade: explicit -> bound -> env -> store -> prompt.

:func:`resolve_credential` looks for a provider's secret in this order and stops at
the first non-empty value:

1. ``api_key=`` passed by the caller (an empty string counts as not given);
2. a key bound for this provider in the current context with
   :func:`using_credentials` -- the bring-your-own-key seam a server uses without
   threading a key through every call;
3. the environment: ``env_var`` first, then the provider's row of
   ``provider_env_vars``, in order, without duplicates (with ``dotenv=True`` a
   project ``.env``, found from the current directory, is loaded on a miss and the
   environment checked again; it never overrides a variable that is already set,
   and like any ``.env`` loader it writes to ``os.environ``, so every later reader
   sees it);
4. ``store``: any mapping keyed by env-var name (a ``config2py`` store, a dict);
   only a missing key moves on, any other error propagates;
5. with ``prompt_if_missing=True`` and an interactive terminal, ``getpass``; the
   answer is written to ``store`` when it is a ``MutableMapping``, else to the
   process environment.

When nothing resolves and ``required=True``, it raises ``error`` (default
:class:`MissingCredentialError`) with a message naming every env var it tried and,
from ``guidance``, where to get a key::

    >>> resolve_credential("acme", api_key="explicit")
    'explicit'
    >>> with using_credentials(acme="bound"):
    ...     resolve_credential("acme")
    'bound'
    >>> resolve_credential("acme", env_var="ACME_SURELY_UNSET_KEY", required=False) is None
    True

Two properties of the binding (step 2) that a server must know:

- **It is shared by provider id across every package using the kit.** A key bound
  as ``openai`` reaches ocracy, aix and any other facade calling OpenAI in that
  context. That is the point of a bring-your-own-key binding, so pick provider ids
  that name the *account* (``openai``, ``fal``, ``elevenlabs``), not the facade.
- **It is a** :class:`~contextvars.ContextVar` **binding**, so it follows the
  context: ``asyncio`` tasks and ``asyncio.to_thread`` see it, but a bare
  ``threading.Thread``, ``ThreadPoolExecutor.submit`` or ``loop.run_in_executor``
  start from an empty context and fall through to the environment (the operator's
  key). Submit ``contextvars.copy_context().run`` to keep the binding.

A package binds its own tables once, with :func:`functools.partial` or a thin
wrapper, and keeps its public names; ocracy's :mod:`ocracy.credentials` is the
worked example. Stdlib only; imports nothing else from ocracy.

**Declaring the credentials a package reads.** A tool that sets a machine up
(a workbench doctor, an onboarding script) needs every key the installed
packages read, without a hand-kept list that drifts. A package declares them as
*rows* under the entry-point group :data:`CREDENTIALS_ENTRY_POINT_GROUP`; the
target is a list of rows or a zero-argument callable returning one::

    [project.entry-points."ocracy.credentials.v1"]
    mypkg = "mypkg.credentials:declared_credentials"

A row is the kit's two tables for one provider, flattened: ``provider``,
``env_vars`` (the canonical name first, then every other name the package reads
it under, i.e. the provider's ``provider_env_vars`` row), and, when known,
``also_requires`` (a list: variables the provider needs *together with* the
key, e.g. an app id or an endpoint; ``env_vars`` are alternatives, these are
not), ``get_key_url`` and ``note`` (its ``guidance``), ``unlocks`` (one line:
what the key turns on) and ``cost`` (one line: what using it costs). :func:`credential_rows`
builds rows from the tables a package already holds; :func:`read_declared_credentials`
reads every installed package's rows. Declaring needs no dependency on ocracy:
the contract is the group name and the row shape. The ``.v1`` is that shape's
version: a breaking change to it is a new group, read beside this one. Each
``also_requires`` item is a plain name; richer needs (alternatives per variable,
per-variable help) arrive as new optional fields, which older readers drop.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import MutableMapping
from pathlib import Path
from contextvars import ContextVar
from typing import Callable, Iterator, Mapping, Optional, Sequence, Union

__all__ = [
    "CREDENTIALS_ENTRY_POINT_GROUP",
    "CREDENTIAL_ROW_FIELDS",
    "credential_rows",
    "normalize_credential_row",
    "read_declared_credentials",
    "MissingCredentialError",
    "resolve_credential",
    "resolve_reference",
    "KeychainStore",
    "keychain_get",
    "SUBPROCESS_TIMEOUT_S",
    "REFERENCE_SCHEMES",
    "env_var_names",
    "credential_help",
    "credential_lines",
    "using_credentials",
    "current_credentials",
]

EnvVars = Union[str, Sequence[str], None]

#: The entry-point group under which a package declares the credentials it reads
#: (see the module docstring). Versioned: ``v1`` is the row shape below.
CREDENTIALS_ENTRY_POINT_GROUP = "ocracy.credentials.v1"

#: The fields of a declared credential row: ``provider`` and ``env_vars`` are
#: required, ``also_requires`` an optional list of names, the rest optional
#: one-line strings.
CREDENTIAL_ROW_FIELDS: tuple = (
    "provider",
    "env_vars",
    "also_requires",
    "get_key_url",
    "note",
    "unlocks",
    "cost",
)

#: Keys bound by :func:`using_credentials`, provider -> key. Replaced, never mutated.
_BOUND: "ContextVar[Optional[Mapping[str, str]]]" = ContextVar(
    "ocracy_kit_bound_credentials", default=None
)


class MissingCredentialError(RuntimeError):
    """A required credential could not be resolved; the message says how to get one.

    Attributes:
        provider: The provider id asked for (or ``None``).
        env_vars: The env vars that were checked, in order.
        get_key_url: Where to get a key, when the guidance table knows.
    """

    def __init__(
        self,
        message: str = "",
        *,
        provider: Optional[str] = None,
        env_vars: Sequence[str] = (),
        get_key_url: Optional[str] = None,
    ) -> None:
        """Carry the ``message`` plus the ``provider``, the ``env_vars`` to set and a ``get_key_url``."""
        super().__init__(message)
        self.provider = provider
        self.env_vars = tuple(env_vars)
        self.get_key_url = get_key_url


def current_credentials() -> dict:
    """The provider keys bound in this context by :func:`using_credentials` (a copy)."""
    return dict(_BOUND.get() or {})


@contextlib.contextmanager
def using_credentials(
    keys: Optional[Mapping[str, Optional[str]]] = None,
    /,
    **provider_keys: Optional[str],
) -> Iterator[dict]:
    """Bind provider keys for the ``with`` block (overlaying any outer binding).

    Pass a mapping for provider ids that are not identifiers (``"google-vision"``)
    or keywords for the rest. Falsy values are ignored, so an optional request
    header can be passed straight through.

    >>> with using_credentials(acme="outer"):
    ...     with using_credentials({"acme": "inner", "other": None}):
    ...         inner = current_credentials()
    ...     outer = current_credentials()
    >>> inner, outer
    ({'acme': 'inner'}, {'acme': 'outer'})
    """
    merged = current_credentials()
    merged.update({k: v for k, v in {**dict(keys or {}), **provider_keys}.items() if v})
    token = _BOUND.set(merged)
    try:
        yield dict(merged)
    finally:
        _BOUND.reset(token)


def env_var_names(
    provider: Optional[str] = None,
    *,
    env_var: EnvVars = None,
    provider_env_vars: Optional[Mapping[str, EnvVars]] = None,
) -> list:
    """The env vars the chain checks: ``env_var`` first, then the provider's row."""
    names = _as_list(env_var)
    if provider and provider_env_vars and provider in provider_env_vars:
        names.extend(_as_list(provider_env_vars[provider]))
    return list(dict.fromkeys(names))


def credential_help(provider: str, *, guidance: Optional[Mapping] = None) -> str:
    """A short, link-bearing "how to get a key" line for ``provider`` (or ``''``).

    ``guidance[provider]`` may carry ``note`` and ``get_key_url``.
    """
    g = (guidance or {}).get(provider)
    if not g:
        return ""
    note = f" {g['note']}" if g.get("note") else ""
    url = f" Get a key: {g['get_key_url']}" if g.get("get_key_url") else ""
    return f"How to get a credential for {provider}:{note}{url}"


def credential_lines(
    env_var: EnvVars, provider: str, *, guidance: Optional[Mapping] = None
) -> list:
    """``export VAR  (get a key: URL)`` lines for an install plan (empty if no var).

    Several env vars (alternatives) are shown as ``A / B``.
    """
    names = _as_list(env_var)
    if not names:
        return []
    g = (guidance or {}).get(provider)
    link = f"  (get a key: {g['get_key_url']})" if g and g.get("get_key_url") else ""
    return [f"export {' / '.join(names)}{link}"]


def resolve_credential(
    provider: Optional[str] = None,
    *,
    api_key: Optional[str] = None,
    env_var: EnvVars = None,
    provider_env_vars: Optional[Mapping[str, EnvVars]] = None,
    guidance: Optional[Mapping] = None,
    store: Optional[Mapping[str, str]] = None,
    dotenv: bool = False,
    prompt_if_missing: bool = False,
    required: bool = True,
    error: Callable[[str], BaseException] = MissingCredentialError,
    hint: str = "",
) -> Optional[str]:
    """Resolve a provider's credential through the chain in the module docstring.

    Args:
        provider: The provider id, used for bindings, table rows and messages.
        api_key: An explicit value; wins when non-empty.
        env_var: Env var name(s) checked before the provider's table row.
        provider_env_vars: The package's provider -> env var(s) table.
        guidance: The package's provider -> ``{note, get_key_url}`` table.
        store: A mapping keyed by env-var name, read after the environment.
        dotenv: On an environment miss, load a project ``.env`` (searched from the
            current directory, never overriding) and look again.
        prompt_if_missing: Ask with ``getpass`` when interactive (last resort).
        required: Raise when nothing resolves; else return ``None``.
        error: The exception to raise, called with the message. When it builds a
            :class:`MissingCredentialError` (or subclass), its ``provider``,
            ``env_vars`` and ``get_key_url`` attributes are filled in.
        hint: An extra sentence for the error message (why this key is needed).

    Returns:
        The secret, or ``None`` when ``required=False`` and nothing resolved.
    """
    if api_key:
        return api_key
    if provider:
        bound = (_BOUND.get() or {}).get(provider)
        if bound:
            return bound
    names = env_var_names(
        provider, env_var=env_var, provider_env_vars=provider_env_vars
    )
    value = _first_env(names)
    if not value and dotenv and _load_dotenv():
        value = _first_env(names)
    if value:
        return value
    if store is not None:
        for name in names:
            value = _store_get(store, name)
            if value:
                return value
    if prompt_if_missing:
        value = _prompt(names, provider, store)
        if value:
            return value
    if required:
        exc = error(_missing_message(provider, names, guidance, hint))
        if isinstance(exc, MissingCredentialError):
            exc.provider, exc.env_vars = provider, tuple(names)
            exc.get_key_url = ((guidance or {}).get(provider) or {}).get("get_key_url")
        raise exc
    return None


#: How much of a ``file:`` secret's first line is read (a line longer than this is cut).
MAX_SECRET_FILE_LINE_BYTES = 64 * 1024

#: Seconds before a helper process (``security``) is abandoned: it never hangs a caller.
SUBPROCESS_TIMEOUT_S = 15


def keychain_get(
    service: str,
    account: Optional[str] = None,
    *,
    run: Optional[Callable] = None,
    timeout: float = SUBPROCESS_TIMEOUT_S,
) -> Optional[str]:
    """A macOS login-Keychain generic password, or ``None`` when there is none.

    Runs ``security find-generic-password -s SERVICE [-a ACCOUNT] -w``. ``None`` also
    when the ``security`` tool is absent (anywhere but macOS), fails or times out. An
    empty ``service`` raises :class:`ValueError`. ``run`` is the process runner
    (default ``subprocess.run`` on macOS; a seam, tests fake it and so need not be on
    macOS). A password the tool prints as hex (a binary one) comes back as that hex.

    >>> from types import SimpleNamespace as NS
    >>> seen = []
    >>> def fake(cmd, **kw):
    ...     seen.append(cmd)
    ...     return NS(returncode=0, stdout="s3cret\\n")
    >>> keychain_get("svc", "me", run=fake)
    's3cret'
    >>> seen[0][-5:]
    ['-a', 'me', '-s', 'svc', '-w']
    """
    if not service:  # `security -s ""` could match any item: never ask
        raise ValueError("a Keychain reference needs a service name")
    if run is None:
        if sys.platform != "darwin":
            return None  # no Keychain here; never run whatever `security` is on PATH
        import subprocess  # lazily: importing the kit starts no process machinery

        run = subprocess.run
    cmd = ["security", "find-generic-password"]
    if account:
        cmd += ["-a", account]
    cmd += ["-s", service, "-w"]
    try:
        out = run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, ValueError) as error:  # no `security`; a NUL in an argument
        if isinstance(error, ValueError):
            raise
        return None
    except Exception as error:  # a timeout of the real runner
        if type(error).__name__ == "TimeoutExpired":
            return None
        raise
    return (out.stdout.strip() or None) if out.returncode == 0 else None


class KeychainStore(Mapping):
    """A read-only store over the macOS login Keychain, for ``resolve_credential(store=...)``.

    A key named ``NAME`` is the generic password of service ``service_prefix + NAME``
    (and ``account``, if given). ``store[name]`` raises :class:`KeyError` when there is
    no such item, which is what the credential chain treats as "not here". The
    Keychain cannot be listed without prompting, so iteration is empty (use ``in``, ``[]``
    and ``.get``) and the store is falsy and equal to ``{}``: test it with ``is not None``,
    never ``if store:``. Each ``in`` or ``[]`` runs one ``security`` call.

    >>> from types import SimpleNamespace as NS
    >>> def fake(cmd, **kw):
    ...     found = cmd[cmd.index("-s") + 1] == "ocracy-OCR_SPACE_API_KEY"
    ...     return NS(returncode=0 if found else 44, stdout="k-123\\n" if found else "")
    >>> store = KeychainStore("ocracy-", run=fake)
    >>> store["OCR_SPACE_API_KEY"]
    'k-123'
    >>> "OTHER" in store
    False
    >>> resolve_credential("ocr", env_var="OCR_SPACE_API_KEY", store=store)
    'k-123'
    """

    def __init__(
        self,
        service_prefix: str = "",
        *,
        account: Optional[str] = None,
        run: Optional[Callable] = None,
    ) -> None:
        self.service_prefix, self.account, self._run = service_prefix, account, run

    def __getitem__(self, name: str) -> str:
        value = keychain_get(self.service_prefix + name, self.account, run=self._run)
        if value is None:
            raise KeyError(name)
        return value

    def __iter__(self):
        return iter(())

    def __len__(self) -> int:
        return 0


def _env_scheme(name: str):
    return (os.environ.get(name) or "").strip() or None, (
        f"the environment variable {name!r}"
    )


def _file_scheme(path: str):
    path = Path(path).expanduser()
    where = f"the file {str(path)!r}"
    try:
        with open(path, "rb") as handle:
            first = handle.readline(MAX_SECRET_FILE_LINE_BYTES)
        return (first.decode("utf-8").strip() or None), where
    except (OSError, UnicodeError):  # absent, a directory, unreadable, not text
        return None, where  # never chain the error: it could carry the file's bytes


def _keychain_scheme(rest: str):
    service, _, account = rest.partition("/")
    if not service:  # `keychain:` or `keychain:/acct`: nothing to look up, said as the caller's error
        return None, "a Keychain reference with no service name"
    where = f"the macOS Keychain item {service!r}"
    if account:
        where += f" (account {account!r})"
    return keychain_get(service, account or None), where


#: Reference schemes: ``scheme -> (rest) -> (value or None, where it looked)``.
REFERENCE_SCHEMES: Mapping[str, Callable] = {
    "env": _env_scheme,
    "keychain": _keychain_scheme,
    "file": _file_scheme,
}


def resolve_reference(
    ref: Optional[str],
    *,
    required: bool = True,
    what: str = "secret",
    schemes: Optional[Mapping[str, Callable]] = None,
    error: Callable[[str], BaseException] = MissingCredentialError,
) -> Optional[str]:
    """The value a configuration string names: where a secret lives, or the value itself.

    - ``env:NAME``: the environment variable ``NAME``;
    - ``keychain:SERVICE`` or ``keychain:SERVICE/ACCOUNT``: the macOS login Keychain;
    - ``file:PATH``: the first line of a file (``~`` expanded);
    - ``literal:VALUE``: ``VALUE`` as it is (for a secret that itself starts like a scheme);
    - anything else: the literal.

    A reference decides what the process reads (``file:`` any readable file, ``env:`` any
    variable) and the value then goes wherever the setting feeds it, so resolve references
    only from settings you trust. A scheme written in the wrong case or after a space
    (``ENV:X``, `` env:X``) is refused rather than taken as a literal secret.

    When the reference names something that is absent, raise ``error(message)``
    (default :class:`MissingCredentialError`), the message saying where it looked, or
    return ``None`` with ``required=False``. ``schemes`` replaces :data:`REFERENCE_SCHEMES`
    (add a scheme, or fake one in a test).

    >>> resolve_reference("plain-value")
    'plain-value'
    >>> os.environ["OCRACY_DOCTEST_REF"] = "x1"
    >>> resolve_reference("env:OCRACY_DOCTEST_REF")
    'x1'
    >>> resolve_reference("env:OCRACY_SURELY_UNSET", required=False) is None
    True
    >>> resolve_reference("env:OCRACY_SURELY_UNSET", what="ntfy topic")
    Traceback (most recent call last):
      ...
    ocracy.kit.credentials.MissingCredentialError: ntfy topic: nothing found in the environment variable OCRACY_SURELY_UNSET
    >>> fake = {**REFERENCE_SCHEMES, "keychain": lambda rest: ("from-kc:" + rest, "fake")}
    >>> resolve_reference("keychain:svc/me", schemes=fake)
    'from-kc:svc/me'
    >>> resolve_reference("keychain:/me", required=False) is None
    True
    """
    if not ref:
        value, where = None, "(no reference given)"
    else:
        known = REFERENCE_SCHEMES if schemes is None else schemes
        scheme, sep, rest = ref.partition(":")
        if sep and scheme == "literal":
            return rest
        resolver = known.get(scheme)
        if sep and resolver is None and scheme.strip().lower() in {*known, "literal"}:
            raise error(
                f"{what}: {scheme!r} looks like a reference scheme but is not "
                f"spelled exactly (known: {', '.join(sorted({*known, 'literal'}))})"
            )
        if not sep or resolver is None:
            return ref
        value, where = resolver(rest)
    if value is None and required:
        raise error(f"{what}: nothing found in {where}")
    return value


def _first_env(names: list) -> Optional[str]:
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


def _as_list(env_var: EnvVars) -> list:
    if not env_var:
        return []
    return [env_var] if isinstance(env_var, str) else list(env_var)


def _store_get(store: Mapping[str, str], name: str) -> Optional[str]:
    try:
        value = store[name]
    except KeyError:
        return None
    return value.strip() if isinstance(value, str) else value


def _load_dotenv() -> bool:
    """Load the ``.env`` found from the cwd, never overriding; ``False`` if none.

    Runs on every environment miss (a miss is rare and about to raise), so a key
    added to ``.env`` mid-session is found without a restart.
    """
    try:
        from dotenv import find_dotenv, load_dotenv  # type: ignore
    except ImportError:
        return False
    path = find_dotenv(usecwd=True)
    return bool(path) and bool(load_dotenv(path, override=False))


def _prompt(names: list, provider: Optional[str], store) -> Optional[str]:
    if sys.stdin is None or not sys.stdin.isatty():
        return None
    import getpass

    label = names[0] if names else (provider or "API key")
    value = getpass.getpass(f"Enter credential for {label}: ").strip()
    if value and names:
        if isinstance(store, MutableMapping):
            store[names[0]] = value
        else:
            os.environ[names[0]] = value
    return value or None


def _missing_message(provider, names, guidance, hint) -> str:
    tried = f" (set one of: {', '.join(names)})" if names else ""
    message = f"No credential found for {provider or 'backend'}{tried}."
    if hint:
        message += f" {hint}"
    help_line = credential_help(provider, guidance=guidance) if provider else ""
    if help_line:
        message += "\n" + help_line
    return message


# --- declaring the credentials a package reads ----------------------------------


def credential_rows(
    provider_env_vars: Mapping[str, EnvVars],
    guidance: Optional[Mapping[str, Mapping]] = None,
    *,
    unlocks: Optional[Mapping[str, str]] = None,
    cost: Optional[Mapping[str, str]] = None,
    also_requires: Optional[Mapping[str, EnvVars]] = None,
) -> list:
    """Declared-credential rows from the kit's tables, one per provider.

    ``provider_env_vars`` and ``guidance`` are the tables a package already binds
    the chain with; ``unlocks`` and ``cost`` are optional ``{provider: line}``
    tables. A provider with no env var is skipped (nothing to set).
    ``also_requires`` is an optional ``{provider: names}`` table of the variables
    needed *with* the key (``env_vars`` are alternatives; these are all required).

    >>> credential_rows(
    ...     {"acme": ["ACME_API_KEY", "ACME_KEY"], "local": None},
    ...     {"acme": {"get_key_url": "https://acme.example/keys"}},
    ...     unlocks={"acme": "acme transcription"},
    ... )
    [{'provider': 'acme', 'env_vars': ['ACME_API_KEY', 'ACME_KEY'], 'get_key_url': 'https://acme.example/keys', 'unlocks': 'acme transcription'}]
    >>> credential_rows({"acme": "ACME_KEY"}, also_requires={"acme": ["ACME_APP_ID"]})
    [{'provider': 'acme', 'env_vars': ['ACME_KEY'], 'also_requires': ['ACME_APP_ID']}]
    """
    rows = []
    for provider, env in provider_env_vars.items():
        names = list(dict.fromkeys(_as_list(env)))
        if not names:
            continue
        row: dict = {"provider": provider, "env_vars": names}
        extra = list(dict.fromkeys(_as_list((also_requires or {}).get(provider))))
        if extra:
            row["also_requires"] = extra
        g = (guidance or {}).get(provider) or {}
        for field in ("get_key_url", "note"):
            if g.get(field):
                row[field] = g[field]
        for field, table in (("unlocks", unlocks), ("cost", cost)):
            if table and table.get(provider):
                row[field] = table[provider]
        rows.append(row)
    return rows


def normalize_credential_row(row: Mapping) -> dict:
    """``row`` checked against the v1 shape: ``ValueError`` names what is wrong.

    ``env_vars`` may be one string; it comes back as a list. Fields outside
    :data:`CREDENTIAL_ROW_FIELDS` are dropped (a newer writer's extras are not
    an error for an older reader).

    >>> normalize_credential_row({"provider": "acme", "env_vars": "ACME_API_KEY", "x": 1})
    {'provider': 'acme', 'env_vars': ['ACME_API_KEY']}
    >>> normalize_credential_row({"provider": "acme", "env_vars": "K", "note": 0})
    Traceback (most recent call last):
        ...
    ValueError: a credential row's note is a string: 0
    >>> normalize_credential_row({"provider": "acme"})
    Traceback (most recent call last):
        ...
    ValueError: a credential row needs env_vars (one name or a list): {'provider': 'acme'}
    """
    if not isinstance(row, Mapping):
        raise ValueError(f"a credential row is a mapping, got {row!r}")
    provider = row.get("provider")
    if not isinstance(provider, str) or not provider:
        raise ValueError(f"a credential row needs a provider: {dict(row)!r}")
    names = _as_list(row.get("env_vars"))
    if not names or not all(isinstance(n, str) and n for n in names):
        raise ValueError(
            f"a credential row needs env_vars (one name or a list): {dict(row)!r}"
        )
    out: dict = {"provider": provider, "env_vars": list(dict.fromkeys(names))}
    extra = row.get("also_requires")
    if extra not in (None, "", [], (), set()):
        extra = _as_list(extra) if isinstance(extra, (str, list, tuple, set)) else None
        if not extra or not all(isinstance(n, str) and n for n in extra):
            raise ValueError(
                "a credential row's also_requires is a name or a list of names: "
                f"{row.get('also_requires')!r}"
            )
        out["also_requires"] = list(dict.fromkeys(extra))
    for field in CREDENTIAL_ROW_FIELDS[3:]:
        value = row.get(field)
        if value is None or value == "":  # absent; anything else must be a string
            continue
        if not isinstance(value, str):
            raise ValueError(f"a credential row's {field} is a string: {value!r}")
        out[field] = value
    return out


def read_declared_credentials(
    group: str = CREDENTIALS_ENTRY_POINT_GROUP,
) -> "tuple[list, list]":
    """``(rows, problems)``: every installed package's declared credentials.

    Each row is :func:`normalize_credential_row`'s, plus ``package`` (the
    distribution that declared it). A declaration that fails to load, or a row
    that is malformed, is a line in ``problems`` rather than an exception, so
    one broken package never hides the others' keys. Reads no key's value.
    """
    from importlib.metadata import entry_points

    rows: list = []
    problems: list = []
    for ep in entry_points(group=group):
        package = ep.dist.name if getattr(ep, "dist", None) is not None else ep.name
        try:
            declared = ep.load()
            declared = declared() if callable(declared) else declared
            found = [
                dict(normalize_credential_row(r), package=package) for r in declared
            ]
        except Exception as e:  # noqa: BLE001 - one broken declaration is a note
            problems.append(f"{package}: {type(e).__name__}: {e}")
            continue
        rows.extend(found)
    return rows, problems
