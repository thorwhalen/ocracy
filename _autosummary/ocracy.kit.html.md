# ocracy.kit

The facade kit: the three helpers every fleet facade used to copy by hand.

One interface over many backends needs the same three mechanisms whatever the
backends do, and until this kit each facade (ocracy, scribed, denote, arioso,
illustration, aix, foley, falaw, voxy) carried its own drifting copy:

- [`translation`](ocracy.kit.translation.html.md#module-ocracy.kit.translation) – canonical kwargs -> native kwargs from a
  declared `param_map`, with an unsupported-parameter policy that never drops
  silently (every drop and clamp comes back as a note);
- [`credentials`](ocracy.kit.credentials.html.md#module-ocracy.kit.credentials) – the key chain (explicit -> bound in context ->
  env -> store -> prompt), whose error names the env vars and where to get a key;
- [`install`](ocracy.kit.install.html.md#module-ocracy.kit.install) – per-OS install plans an agent can act on;
- [`ledger`](ocracy.kit.ledger.html.md#module-ocracy.kit.ledger) – the filterable catalog over a facade’s
  `backends.json`, with `implemented` computed from its registry.

Usage:

```default
from ocracy.kit import make_translator, resolve_credential, using_credentials

translate = make_translator(BACKEND_CONFIG["param_map"], backend="acme",
                            on_unsupported="note", always_raise=("seed",))
t = translate(canonical_kwargs)        # t.kwargs, t.notes, t.dropped
key = resolve_credential("acme", env_var="ACME_API_KEY", api_key=api_key)
```

Every module here is stdlib-only and imports nothing from ocracy outside
`ocracy.kit`, so the kit can move to its own distribution without a rewrite.
The decisions behind its shape are in `docs/adr/0001-facade-kit.md`.

### Functions

| [`make_translator`](#ocracy.kit.make_translator)(param_map, \*[, backend, ...])    | Build `translate(kwargs, *, on_unsupported=None) -> Translation` from a map.                                              |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`check_range`](#ocracy.kit.check_range)(name, value, spec)                    | Raise `ValueError` unless `value` fits `spec`'s `min`/`max`/`choices`.                                                    |
| [`resolve_credential`](#ocracy.kit.resolve_credential)([provider, api_key, ...])      | Resolve a provider's credential through the chain in the module docstring.                                                |
| [`resolve_reference`](#ocracy.kit.resolve_reference)(ref, \*[, required, what, ...]) | The value a configuration string names: where a secret lives, or the value itself.                                        |
| [`using_credentials`](#ocracy.kit.using_credentials)([keys])                         | Bind provider keys for the `with` block (overlaying any outer binding).                                                   |
| [`current_credentials`](#ocracy.kit.current_credentials)()                             | The provider keys bound in this context by [`using_credentials()`](#ocracy.kit.using_credentials) (a copy). |
| [`env_var_names`](#ocracy.kit.env_var_names)([provider, env_var, ...])           | The env vars the chain checks: `env_var` first, then the provider's row.                                                  |
| [`credential_help`](#ocracy.kit.credential_help)(provider, \*[, guidance])         | A short, link-bearing "how to get a key" line for `provider` (or `''`).                                                   |
| [`credential_lines`](#ocracy.kit.credential_lines)(env_var, provider, \*[, ...])    | `export VAR  (get a key: URL)` lines for an install plan (empty if no var).                                               |
| [`credential_rows`](#ocracy.kit.credential_rows)(provider_env_vars[, ...])         | Declared-credential rows from the kit's tables, one per provider.                                                         |
| [`read_declared_credentials`](#ocracy.kit.read_declared_credentials)([group])                | `(rows, problems)`: every installed package's declared credentials.                                                       |
| [`build_requirements`](#ocracy.kit.build_requirements)(backend_id, \*, package, ...)  | Build [`Requirements`](#ocracy.kit.Requirements) for `backend_id` from its recipe and known facts.     |
| [`run_install`](#ocracy.kit.run_install)(req, \*, package[, yes, ...])         | Plan (default) or run (`yes=True`) the pip install that `req` describes.                                                  |
| [`current_platform`](#ocracy.kit.current_platform)()                                | `'darwin'`, `'linux'`, `'windows'`, or `sys.platform` for anything else.                                                  |

### Classes

| [`Translation`](#ocracy.kit.Translation)([kwargs, notes, dropped])             | What a translator produced: the native kwargs, and every change it made.                                         |
|----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------|
| [`KeychainStore`](#ocracy.kit.KeychainStore)([service_prefix, account, run])     | A read-only store over the macOS login Keychain, for `resolve_credential(store=...)`.                            |
| [`Requirements`](#ocracy.kit.Requirements)(backend_id, implemented, ...[, ...]) | What a backend needs to run, structured for an agent to act on.                                                  |
| [`Catalog`](#ocracy.kit.Catalog)([path, records, default_path, ...])       | A filterable, dict-like collection of [`BackendInfo`](#ocracy.kit.BackendInfo), keyed by id. |
| [`BackendInfo`](#ocracy.kit.BackendInfo)(record, \*[, implemented])            | One backend's ledger entry: a read-only record, by key or by attribute.                                          |

### Exceptions

| [`UnsupportedParameter`](#ocracy.kit.UnsupportedParameter)                             | A backend cannot honour a parameter, and the policy says not to drop it.      |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`MissingCredentialError`](#ocracy.kit.MissingCredentialError)([message, provider, ...]) | A required credential could not be resolved; the message says how to get one. |

### *class* ocracy.kit.BackendInfo(record, , implemented=False)

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)

One backend’s ledger entry: a read-only record, by key or by attribute.

New fields added to the JSON are available at once (`info.price_note`,
`info["price_note"]`) with no code change; a few common fields get typed
properties.

#### *property* id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The backend id (`""` if absent).

#### *property* implemented *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether a working facade exists for this backend.

#### *property* is_local *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the engine runs locally.

#### *property* is_remote *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the engine is a remote service.

#### *property* name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The display name, falling back to the id.

#### to_dict()

A plain-dict copy of the record.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* ocracy.kit.Catalog(path=None, \*, records=None, default_path=None, env_var=None, implemented=<function \_nothing_implemented>, text_fields=frozenset({'beyond_text', 'languages_note', 'output_formats'}), capability_suffixes=(), compare_fields=('name', 'is_local', 'is_remote', 'open_source', 'pricing_model', 'price_note', 'accuracy_tier', 'languages_count', 'best_for'))

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)

A filterable, dict-like collection of [`BackendInfo`](#ocracy.kit.BackendInfo), keyed by id.

Loaded lazily from `path`, else from the `env_var` environment variable,
else from `default_path`; a missing file is an empty catalog. `records`
gives the records directly instead. [`filter()`](#ocracy.kit.Catalog.filter) returns a new `Catalog`
with the same settings over the matching subset, so filters compose:

```default
catalog.filter(is_remote=True).filter(pricing_model="free_tier_then_paid")
```

* **Parameters:**
  * **path** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – The ledger JSON (a `{"backends": [...]}` object or a bare list).
  * **records** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]) – The records themselves, instead of a file.
  * **default_path** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Where the ledger lives when neither `path` nor the
    environment says otherwise.
  * **env_var** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – An environment variable that overrides `default_path`.
  * **implemented** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Returns the ids that have a working adapter; called once,
    on first load (a filtered subset reuses the flags already computed).
    An exception it raises propagates: catch it in the binding if a
    broken registry should read as “nothing implemented”.
  * **text_fields** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Fields filtered by case-insensitive membership.
  * **capability_suffixes** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Extra field-name suffixes [`can()`](#ocracy.kit.Catalog.can) checks besides
    the capability’s own field: `("_formula",)` makes `can("math")`
    also read `math_formula`.
  * **compare_fields** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Default columns of [`compare()`](#ocracy.kit.Catalog.compare).

`text_fields`, `capability_suffixes` and `compare_fields` take
collections of names; a bare string is refused rather than split into letters.
A subclass binding a facade’s data should keep no derived state of its own:
[`filter()`](#ocracy.kit.Catalog.filter) builds a subset from these settings alone.

#### can(capability)

Backends with `capability`: listed in `beyond_text`, or a field set.

A field counts when it is named `capability`, or that plus one of the
catalog’s `capability_suffixes`, and its value is one of
`CAPABILITY_VALUES`.

* **Return type:**
  [`Catalog`](ocracy.kit.ledger.html.md#ocracy.kit.ledger.Catalog)

#### compare(ids=None, , fields=None)

A trimmed, side-by-side view of selected backends and fields.

* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### filter(, predicate=None, implemented=None, \*\*criteria)

Return a new `Catalog` of backends matching every criterion.

* **Parameters:**
  * **predicate** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`BackendInfo`](ocracy.kit.ledger.html.md#ocracy.kit.ledger.BackendInfo)], [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]) – An arbitrary `BackendInfo -> bool` callable.
  * **implemented** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)]) – If set, keep only (un)implemented backends.
  * **\*\*criteria** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – `field=value` constraints. `value` may be a
    set/list/tuple meaning “one of”. The catalog’s text fields (by
    default `languages_note`, `beyond_text`, `output_formats`)
    use a case-insensitive substring match.
* **Return type:**
  [`Catalog`](ocracy.kit.ledger.html.md#ocracy.kit.ledger.Catalog)

Example:

```default
catalog.filter(is_local=True, open_source=True)
```

#### *property* ids *: [List](https://docs.python.org/3/library/typing.html#typing.List)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

All backend ids, sorted.

#### supports_language(language)

Backends whose `languages_note` mentions `language` (name or code).

* **Return type:**
  [`Catalog`](ocracy.kit.ledger.html.md#ocracy.kit.ledger.Catalog)

#### to_dataframe(, columns=None)

Return a pandas DataFrame of the catalog (pandas imported lazily).

#### to_records()

All records as plain dicts.

* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### *class* ocracy.kit.KeychainStore(service_prefix='', , account=None, run=None)

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

A read-only store over the macOS login Keychain, for `resolve_credential(store=...)`.

A key named `NAME` is the generic password of service `service_prefix + NAME`
(and `account`, if given). `store[name]` raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) when there is
no such item, which is what the credential chain treats as “not here”. The
Keychain cannot be listed without prompting, so iteration is empty (use `in`, `[]`
and `.get`) and the store is falsy and equal to `{}`: test it with `is not None`,
never `if store:`. Each `in` or `[]` runs one `security` call.

```pycon
>>> from types import SimpleNamespace as NS
>>> def fake(cmd, **kw):
...     found = cmd[cmd.index("-s") + 1] == "ocracy-OCR_SPACE_API_KEY"
...     return NS(returncode=0 if found else 44, stdout="k-123\n" if found else "")
>>> store = KeychainStore("ocracy-", run=fake)
>>> store["OCR_SPACE_API_KEY"]
'k-123'
>>> "OTHER" in store
False
>>> resolve_credential("ocr", env_var="OCR_SPACE_API_KEY", store=store)
'k-123'
```

### *exception* ocracy.kit.MissingCredentialError(message='', , provider=None, env_vars=(), get_key_url=None)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A required credential could not be resolved; the message says how to get one.

#### provider

The provider id asked for (or `None`).

#### env_vars

The env vars that were checked, in order.

#### get_key_url

Where to get a key, when the guidance table knows.

### *class* ocracy.kit.Requirements(backend_id, implemented, available, is_local, is_remote, pip_command, extra=None, system=list(), system_note=None, gpu=None, weights=None, heavy=False, alternative=None, credentials=list(), notes=list(), verify_command=None, alternative_label='Lighter alternative')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a backend needs to run, structured for an agent to act on.

#### instructions()

An agent- and human-readable, copy-pasteable install plan.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### *class* ocracy.kit.Translation(kwargs=dict(), notes=list(), dropped=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a translator produced: the native kwargs, and every change it made.

#### kwargs

The native kwargs to pass to the backend.

* **Type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### notes

One human-readable line per drop or clamp, for the facade’s result.

* **Type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### dropped

The canonical names that were dropped.

* **Type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### *exception* ocracy.kit.UnsupportedParameter

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A backend cannot honour a parameter, and the policy says not to drop it.

### ocracy.kit.build_requirements(backend_id, , package, implemented, available, recipe=None, is_local=False, is_remote=False, ledger_pip='', credentials=(), platform=None, verify_command=None, unimplemented_note=None, alternative_label='Lighter alternative')

Build [`Requirements`](#ocracy.kit.Requirements) for `backend_id` from its recipe and known facts.

* **Parameters:**
  * **backend_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The backend’s id.
  * **package** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The distribution whose extra installs it (`pip install "pkg[x]"`).
  * **implemented** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether the package ships a facade for it.
  * **available** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether it is usable right now (the package’s own probe).
  * **recipe** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – Its row of the package’s recipes table (see the module docstring).
  * **is_remote** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – From the backend’s config or ledger record.
  * **ledger_pip** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The ledger’s install line, used for a backend not implemented.
  * **credentials** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – `export` lines (see [`credential_lines()`](ocracy.kit.credentials.html.md#ocracy.kit.credentials.credential_lines)).
  * **platform** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Override [`current_platform()`](#ocracy.kit.current_platform) (for tests and docs).
  * **verify_command** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The shell line shown as `Verify:`.
  * **unimplemented_note** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Appended to `notes` when not implemented.
  * **alternative_label** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The wording before `alt` in the instructions.
* **Return type:**
  [`Requirements`](ocracy.kit.install.html.md#ocracy.kit.install.Requirements)

### ocracy.kit.check_range(name, value, spec)

Raise `ValueError` unless `value` fits `spec`’s `min`/`max`/`choices`.

The standalone form of the translator’s `out_of_range='raise'` check; returns
`value` unchanged. `None` is “unset” and always fits.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### ocracy.kit.credential_help(provider, , guidance=None)

A short, link-bearing “how to get a key” line for `provider` (or `''`).

`guidance[provider]` may carry `note` and `get_key_url`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ocracy.kit.credential_lines(env_var, provider, , guidance=None)

`export VAR  (get a key: URL)` lines for an install plan (empty if no var).

Several env vars (alternatives) are shown as `A / B`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.kit.credential_rows(provider_env_vars, guidance=None, , unlocks=None, cost=None, also_requires=None)

Declared-credential rows from the kit’s tables, one per provider.

`provider_env_vars` and `guidance` are the tables a package already binds
the chain with; `unlocks` and `cost` are optional `{provider: line}`
tables. A provider with no env var is skipped (nothing to set).
`also_requires` is an optional `{provider: names}` table of the variables
needed *with* the key (`env_vars` are alternatives; these are all required).

```pycon
>>> credential_rows(
...     {"acme": ["ACME_API_KEY", "ACME_KEY"], "local": None},
...     {"acme": {"get_key_url": "https://acme.example/keys"}},
...     unlocks={"acme": "acme transcription"},
... )
[{'provider': 'acme', 'env_vars': ['ACME_API_KEY', 'ACME_KEY'], 'get_key_url': 'https://acme.example/keys', 'unlocks': 'acme transcription'}]
>>> credential_rows({"acme": "ACME_KEY"}, also_requires={"acme": ["ACME_APP_ID"]})
[{'provider': 'acme', 'env_vars': ['ACME_KEY'], 'also_requires': ['ACME_APP_ID']}]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.kit.current_credentials()

The provider keys bound in this context by [`using_credentials()`](#ocracy.kit.using_credentials) (a copy).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### ocracy.kit.current_platform()

`'darwin'`, `'linux'`, `'windows'`, or `sys.platform` for anything else.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ocracy.kit.env_var_names(provider=None, , env_var=None, provider_env_vars=None)

The env vars the chain checks: `env_var` first, then the provider’s row.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.kit.make_translator(param_map, , backend='', on_unsupported='warn', always_raise=(), vocabulary=None, passthrough=(), skip_none=False, out_of_range='raise', stacklevel=2)

Build `translate(kwargs, *, on_unsupported=None) -> Translation` from a map.

* **Parameters:**
  * **param_map** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – Canonical name -> spec (see the module docstring). Specs are
    validated here, so a malformed map fails when the backend loads, not on
    the first call that happens to use the bad entry.
  * **backend** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The backend’s name, used in notes and errors.
  * **on_unsupported** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The backend’s policy (one of `POLICIES`).
  * **always_raise** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Canonical names that raise under the backend’s policy because
    dropping them changes what the caller gets.
  * **vocabulary** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – The facade’s canonical names -> their default values. Enables
    “not asked for” detection and “not a parameter of” wording.
  * **passthrough** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Names passed through untranslated and unreported.
  * **skip_none** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Treat a `None` value as unset: never sent, never reported.
  * **out_of_range** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The default for specs that do not set their own.
  * **stacklevel** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – The frame a `'warn'` points at, counted from the code that
    calls `translate` (1 = that code, 2 = its caller).
* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Translation`](ocracy.kit.translation.html.md#ocracy.kit.translation.Translation)]
* **Returns:**
  `translate`. Its optional `on_unsupported=` is the *caller’s* policy for
  this one call; when given it replaces both the backend’s policy and
  `always_raise`.

### ocracy.kit.read_declared_credentials(group='ocracy.credentials.v1')

`(rows, problems)`: every installed package’s declared credentials.

Each row is `normalize_credential_row()`’s, plus `package` (the
distribution that declared it). A declaration that fails to load, or a row
that is malformed, is a line in `problems` rather than an exception, so
one broken package never hides the others’ keys. Reads no key’s value.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### ocracy.kit.resolve_credential(provider=None, \*, api_key=None, env_var=None, provider_env_vars=None, guidance=None, store=None, dotenv=False, prompt_if_missing=False, required=True, error=<class 'ocracy.kit.credentials.MissingCredentialError'>, hint='')

Resolve a provider’s credential through the chain in the module docstring.

* **Parameters:**
  * **provider** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The provider id, used for bindings, table rows and messages.
  * **api_key** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – An explicit value; wins when non-empty.
  * **env_var** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Env var name(s) checked before the provider’s table row.
  * **provider_env_vars** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]]]) – The package’s provider -> env var(s) table.
  * **guidance** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – The package’s provider -> `{note, get_key_url}` table.
  * **store** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – A mapping keyed by env-var name, read after the environment.
  * **dotenv** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – On an environment miss, load a project `.env` (searched from the
    current directory, never overriding) and look again.
  * **prompt_if_missing** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Ask with `getpass` when interactive (last resort).
  * **required** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Raise when nothing resolves; else return `None`.
  * **error** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`BaseException`](https://docs.python.org/3/builtins/exceptions.html#BaseException)]) – The exception to raise, called with the message. When it builds a
    [`MissingCredentialError`](#ocracy.kit.MissingCredentialError) (or subclass), its `provider`,
    `env_vars` and `get_key_url` attributes are filled in.
  * **hint** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – An extra sentence for the error message (why this key is needed).
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  The secret, or `None` when `required=False` and nothing resolved.

### ocracy.kit.resolve_reference(ref, \*, required=True, what='secret', schemes=None, error=<class 'ocracy.kit.credentials.MissingCredentialError'>)

The value a configuration string names: where a secret lives, or the value itself.

- `env:NAME`: the environment variable `NAME`;
- `keychain:SERVICE` or `keychain:SERVICE/ACCOUNT`: the macOS login Keychain;
- `file:PATH`: the first line of a file (`~` expanded);
- `literal:VALUE`: `VALUE` as it is (for a secret that itself starts like a scheme);
- anything else: the literal.

A reference decides what the process reads (`file:` any readable file, `env:` any
variable) and the value then goes wherever the setting feeds it, so resolve references
only from settings you trust. A scheme written in the wrong case or after a space
(`ENV:X`, \`\` env:X\`\`) is refused rather than taken as a literal secret.

When the reference names something that is absent, raise `error(message)`
(default [`MissingCredentialError`](#ocracy.kit.MissingCredentialError)), the message saying where it looked, or
return `None` with `required=False`. `schemes` replaces `REFERENCE_SCHEMES`
(add a scheme, or fake one in a test).

```pycon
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
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### ocracy.kit.run_install(req, , package, yes=False, verify_code=None, upgrade=False)

Plan (default) or run (`yes=True`) the pip install that `req` describes.

* **Parameters:**
  * **req** ([`Requirements`](ocracy.kit.install.html.md#ocracy.kit.install.Requirements)) – The plan, from [`build_requirements()`](#ocracy.kit.build_requirements).
  * **package** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The distribution whose extra to install.
  * **yes** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Actually run pip; otherwise a dry run that changes nothing.
  * **verify_code** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Python source run in a fresh interpreter after a successful
    install; `available_after` is whether it printed `True`.
  * **upgrade** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pass `--upgrade` to pip.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  `{backend, requirements, ran, available_before, message?, pip_argv?,
  returncode?, stdout_tail?, stderr_tail?, available_after?, system_todo?}`.

### ocracy.kit.using_credentials(keys=None, , \*\*provider_keys)

Bind provider keys for the `with` block (overlaying any outer binding).

Pass a mapping for provider ids that are not identifiers (`"google-vision"`)
or keywords for the rest. Falsy values are ignored, so an optional request
header can be passed straight through.

```pycon
>>> with using_credentials(acme="outer"):
...     with using_credentials({"acme": "inner", "other": None}):
...         inner = current_credentials()
...     outer = current_credentials()
>>> inner, outer
({'acme': 'inner'}, {'acme': 'outer'})
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### Modules

| [`credentials`](ocracy.kit.credentials.html.md#module-ocracy.kit.credentials)   | One credential chain for every facade: explicit -> bound -> env -> store -> prompt.   |
|----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`install`](ocracy.kit.install.html.md#module-ocracy.kit.install)           | Install plans: what a backend needs on *this* OS, as data an agent can act on.        |
| [`ledger`](ocracy.kit.ledger.html.md#module-ocracy.kit.ledger)             | The ledger loader: a filterable catalog over a facade's `backends.json`.              |
| [`translation`](ocracy.kit.translation.html.md#module-ocracy.kit.translation)   | Canonical -> native keyword translation, with an honest unsupported-parameter policy. |
