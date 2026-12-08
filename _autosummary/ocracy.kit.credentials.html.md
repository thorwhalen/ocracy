# ocracy.kit.credentials

One credential chain for every facade: explicit -> bound -> env -> store -> prompt.

[`resolve_credential()`](#ocracy.kit.credentials.resolve_credential) looks for a provider’s secret in this order and stops at
the first non-empty value:

1. `api_key=` passed by the caller (an empty string counts as not given);
2. a key bound for this provider in the current context with
   [`using_credentials()`](#ocracy.kit.credentials.using_credentials) – the bring-your-own-key seam a server uses without
   > threading a key through every call;
3. the environment: `env_var` first, then the provider’s row of
   `provider_env_vars`, in order, without duplicates (with `dotenv=True` a
   project `.env`, found from the current directory, is loaded on a miss and the
   environment checked again; it never overrides a variable that is already set,
   and like any `.env` loader it writes to `os.environ`, so every later reader
   sees it);
4. `store`: any mapping keyed by env-var name (a `config2py` store, a dict);
   only a missing key moves on, any other error propagates;
5. with `prompt_if_missing=True` and an interactive terminal, `getpass`; the
   answer is written to `store` when it is a `MutableMapping`, else to the
   process environment.

When nothing resolves and `required=True`, it raises `error` (default
[`MissingCredentialError`](#ocracy.kit.credentials.MissingCredentialError)) with a message naming every env var it tried and,
from `guidance`, where to get a key:

```default
>>> resolve_credential("acme", api_key="explicit")
'explicit'
>>> with using_credentials(acme="bound"):
...     resolve_credential("acme")
'bound'
>>> resolve_credential("acme", env_var="ACME_SURELY_UNSET_KEY", required=False) is None
True
```

Two properties of the binding (step 2) that a server must know:

- **It is shared by provider id across every package using the kit.** A key bound
  as `openai` reaches ocracy, aix and any other facade calling OpenAI in that
  context. That is the point of a bring-your-own-key binding, so pick provider ids
  that name the *account* (`openai`, `fal`, `elevenlabs`), not the facade.
- **It is a** [`ContextVar`](https://docs.python.org/3/library/contextvars.html#contextvars.ContextVar) **binding**, so it follows the
  context: `asyncio` tasks and `asyncio.to_thread` see it, but a bare
  `threading.Thread`, `ThreadPoolExecutor.submit` or `loop.run_in_executor`
  start from an empty context and fall through to the environment (the operator’s
  key). Submit `contextvars.copy_context().run` to keep the binding.

A package binds its own tables once, with [`functools.partial()`](https://docs.python.org/3/library/functools.html#functools.partial) or a thin
wrapper, and keeps its public names; ocracy’s [`ocracy.credentials`](ocracy.credentials.html.md#module-ocracy.credentials) is the
worked example. Stdlib only; imports nothing else from ocracy.

**Declaring the credentials a package reads.** A tool that sets a machine up
(a workbench doctor, an onboarding script) needs every key the installed
packages read, without a hand-kept list that drifts. A package declares them as
*rows* under the entry-point group [`CREDENTIALS_ENTRY_POINT_GROUP`](#ocracy.kit.credentials.CREDENTIALS_ENTRY_POINT_GROUP); the
target is a list of rows or a zero-argument callable returning one:

```default
[project.entry-points."ocracy.credentials.v1"]
mypkg = "mypkg.credentials:declared_credentials"
```

A row is the kit’s two tables for one provider, flattened: `provider`,
`env_vars` (the canonical name first, then every other name the package reads
it under, i.e. the provider’s `provider_env_vars` row), and, when known,
`also_requires` (a list: variables the provider needs *together with* the
key, e.g. an app id or an endpoint; `env_vars` are alternatives, these are
not), `get_key_url` and `note` (its `guidance`), `unlocks` (one line:
what the key turns on) and `cost` (one line: what using it costs). [`credential_rows()`](#ocracy.kit.credentials.credential_rows)
builds rows from the tables a package already holds; [`read_declared_credentials()`](#ocracy.kit.credentials.read_declared_credentials)
reads every installed package’s rows. Declaring needs no dependency on ocracy:
the contract is the group name and the row shape. The `.v1` is that shape’s
version: a breaking change to it is a new group, read beside this one. Each
`also_requires` item is a plain name; richer needs (alternatives per variable,
per-variable help) arrive as new optional fields, which older readers drop.

### Module Attributes

| [`CREDENTIALS_ENTRY_POINT_GROUP`](#ocracy.kit.credentials.CREDENTIALS_ENTRY_POINT_GROUP)   | The entry-point group under which a package declares the credentials it reads (see the module docstring).              |
|----------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------|
| [`CREDENTIAL_ROW_FIELDS`](#ocracy.kit.credentials.CREDENTIAL_ROW_FIELDS)           | `provider` and `env_vars` are required, `also_requires` an optional list of names, the rest optional one-line strings. |
| [`SUBPROCESS_TIMEOUT_S`](#ocracy.kit.credentials.SUBPROCESS_TIMEOUT_S)            | it never hangs a caller.                                                                                               |
| [`REFERENCE_SCHEMES`](#ocracy.kit.credentials.REFERENCE_SCHEMES)               | `scheme -> (rest) -> (value or None, where it looked)`.                                                                |

### Functions

| [`credential_rows`](#ocracy.kit.credentials.credential_rows)(provider_env_vars[, ...])         | Declared-credential rows from the kit's tables, one per provider.                                                         |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`normalize_credential_row`](#ocracy.kit.credentials.normalize_credential_row)(row)                     | `row` checked against the v1 shape: `ValueError` names what is wrong.                                                     |
| [`read_declared_credentials`](#ocracy.kit.credentials.read_declared_credentials)([group])                | `(rows, problems)`: every installed package's declared credentials.                                                       |
| [`resolve_credential`](#ocracy.kit.credentials.resolve_credential)([provider, api_key, ...])      | Resolve a provider's credential through the chain in the module docstring.                                                |
| [`resolve_reference`](#ocracy.kit.credentials.resolve_reference)(ref, \*[, required, what, ...]) | The value a configuration string names: where a secret lives, or the value itself.                                        |
| [`keychain_get`](#ocracy.kit.credentials.keychain_get)(service[, account, run, timeout])    | A macOS login-Keychain generic password, or `None` when there is none.                                                    |
| [`env_var_names`](#ocracy.kit.credentials.env_var_names)([provider, env_var, ...])           | The env vars the chain checks: `env_var` first, then the provider's row.                                                  |
| [`credential_help`](#ocracy.kit.credentials.credential_help)(provider, \*[, guidance])         | A short, link-bearing "how to get a key" line for `provider` (or `''`).                                                   |
| [`credential_lines`](#ocracy.kit.credentials.credential_lines)(env_var, provider, \*[, ...])    | `export VAR  (get a key: URL)` lines for an install plan (empty if no var).                                               |
| [`using_credentials`](#ocracy.kit.credentials.using_credentials)([keys])                         | Bind provider keys for the `with` block (overlaying any outer binding).                                                   |
| [`current_credentials`](#ocracy.kit.credentials.current_credentials)()                             | The provider keys bound in this context by [`using_credentials()`](#ocracy.kit.credentials.using_credentials) (a copy). |

### Classes

| [`KeychainStore`](#ocracy.kit.credentials.KeychainStore)([service_prefix, account, run])   | A read-only store over the macOS login Keychain, for `resolve_credential(store=...)`.   |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|

### Exceptions

| [`MissingCredentialError`](#ocracy.kit.credentials.MissingCredentialError)([message, provider, ...])   | A required credential could not be resolved; the message says how to get one.   |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|

### ocracy.kit.credentials.CREDENTIALS_ENTRY_POINT_GROUP *= 'ocracy.credentials.v1'*

The entry-point group under which a package declares the credentials it reads
(see the module docstring). Versioned: `v1` is the row shape below.

### ocracy.kit.credentials.CREDENTIAL_ROW_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)* *= ('provider', 'env_vars', 'also_requires', 'get_key_url', 'note', 'unlocks', 'cost')*

`provider` and `env_vars` are
required, `also_requires` an optional list of names, the rest optional
one-line strings.

* **Type:**
  The fields of a declared credential row

### *class* ocracy.kit.credentials.KeychainStore(service_prefix='', , account=None, run=None)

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

### *exception* ocracy.kit.credentials.MissingCredentialError(message='', , provider=None, env_vars=(), get_key_url=None)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A required credential could not be resolved; the message says how to get one.

#### provider

The provider id asked for (or `None`).

#### env_vars

The env vars that were checked, in order.

#### get_key_url

Where to get a key, when the guidance table knows.

### ocracy.kit.credentials.REFERENCE_SCHEMES *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Callable](https://docs.python.org/3/library/typing.html#typing.Callable)]* *= {'env': <function \_env_scheme>, 'file': <function \_file_scheme>, 'keychain': <function \_keychain_scheme>}*

`scheme -> (rest) -> (value or None, where it looked)`.

* **Type:**
  Reference schemes

### ocracy.kit.credentials.SUBPROCESS_TIMEOUT_S *= 15*

it never hangs a caller.

* **Type:**
  Seconds before a helper process (`security`) is abandoned

### ocracy.kit.credentials.credential_help(provider, , guidance=None)

A short, link-bearing “how to get a key” line for `provider` (or `''`).

`guidance[provider]` may carry `note` and `get_key_url`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ocracy.kit.credentials.credential_lines(env_var, provider, , guidance=None)

`export VAR  (get a key: URL)` lines for an install plan (empty if no var).

Several env vars (alternatives) are shown as `A / B`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.kit.credentials.credential_rows(provider_env_vars, guidance=None, , unlocks=None, cost=None, also_requires=None)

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

### ocracy.kit.credentials.current_credentials()

The provider keys bound in this context by [`using_credentials()`](#ocracy.kit.credentials.using_credentials) (a copy).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### ocracy.kit.credentials.env_var_names(provider=None, , env_var=None, provider_env_vars=None)

The env vars the chain checks: `env_var` first, then the provider’s row.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.kit.credentials.keychain_get(service, account=None, , run=None, timeout=15)

A macOS login-Keychain generic password, or `None` when there is none.

Runs `security find-generic-password -s SERVICE [-a ACCOUNT] -w`. `None` also
when the `security` tool is absent (anywhere but macOS), fails or times out. An
empty `service` raises [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError). `run` is the process runner
(default `subprocess.run` on macOS; a seam, tests fake it and so need not be on
macOS). A password the tool prints as hex (a binary one) comes back as that hex.

```pycon
>>> from types import SimpleNamespace as NS
>>> seen = []
>>> def fake(cmd, **kw):
...     seen.append(cmd)
...     return NS(returncode=0, stdout="s3cret\n")
>>> keychain_get("svc", "me", run=fake)
's3cret'
>>> seen[0][-5:]
['-a', 'me', '-s', 'svc', '-w']
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### ocracy.kit.credentials.normalize_credential_row(row)

`row` checked against the v1 shape: `ValueError` names what is wrong.

`env_vars` may be one string; it comes back as a list. Fields outside
[`CREDENTIAL_ROW_FIELDS`](#ocracy.kit.credentials.CREDENTIAL_ROW_FIELDS) are dropped (a newer writer’s extras are not
an error for an older reader).

```pycon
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
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### ocracy.kit.credentials.read_declared_credentials(group='ocracy.credentials.v1')

`(rows, problems)`: every installed package’s declared credentials.

Each row is [`normalize_credential_row()`](#ocracy.kit.credentials.normalize_credential_row)’s, plus `package` (the
distribution that declared it). A declaration that fails to load, or a row
that is malformed, is a line in `problems` rather than an exception, so
one broken package never hides the others’ keys. Reads no key’s value.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### ocracy.kit.credentials.resolve_credential(provider=None, \*, api_key=None, env_var=None, provider_env_vars=None, guidance=None, store=None, dotenv=False, prompt_if_missing=False, required=True, error=<class 'ocracy.kit.credentials.MissingCredentialError'>, hint='')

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
    [`MissingCredentialError`](#ocracy.kit.credentials.MissingCredentialError) (or subclass), its `provider`,
    `env_vars` and `get_key_url` attributes are filled in.
  * **hint** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – An extra sentence for the error message (why this key is needed).
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  The secret, or `None` when `required=False` and nothing resolved.

### ocracy.kit.credentials.resolve_reference(ref, \*, required=True, what='secret', schemes=None, error=<class 'ocracy.kit.credentials.MissingCredentialError'>)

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
(default [`MissingCredentialError`](#ocracy.kit.credentials.MissingCredentialError)), the message saying where it looked, or
return `None` with `required=False`. `schemes` replaces [`REFERENCE_SCHEMES`](#ocracy.kit.credentials.REFERENCE_SCHEMES)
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

### ocracy.kit.credentials.using_credentials(keys=None, , \*\*provider_keys)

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
