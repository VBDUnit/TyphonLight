<!-- SPDX-License-Identifier: CC-BY-4.0 -->
<!-- Copyright (c) 2026 Dmitry Moskvin (VBDUnit) -->

# TyphonLight

**English** · [Русский](README_RU.md)

TyphonLight is a sandboxed interpreter for a restricted subset of Python with **zero third-party runtime dependencies**. Its lexer, parser, and interpreter are implemented in Python using only the standard library. Scripts can calculate, process text, and use the built-in regular expression engine within a per-run work budget.

| Area | Support |
|---|---|
| Scripts | Numeric and collection types, loops, comprehensions, functions, and exception handling. Pass application data through `inputs`. |
| Regular expressions | Built-in TyphonRegex via `import re` in a script and `typhon_light.tre` in host code. |
| Execution | Synchronous and asynchronous APIs, worker processes by default, and a per-run work budget. |
| Help | A language reference generated from the supported interface, suitable for including in an agent prompt. |

The script environment exposes the built-in modules `math` and `re` (with `tre` as a compatibility alias). It provides no file, network, clock, or random interfaces. [TyphonHeavy](https://github.com/VBDUnit/TyphonHeavy) also supports host-provided libraries and file access governed by rules.

## Quick start

Requires Python 3.11 or later. Run the examples from the root of a source checkout.

```sh
git clone https://github.com/VBDUnit/TyphonLight.git
cd TyphonLight
```

```python
import typhon_light as typhon

result = typhon.run(
    "sum(x * x for x in values)",
    serotonin=1_000_000,
    inputs={"values": [2, 3, 5]},
)
assert result.ok, result.error
print(result.value)  # 38
```

The last expression supplies the result. `result.output` contains text from `print`. If a script fails, `result.error` carries the error kind, message, and source position when available. `await typhon.run_async(...)` supports a callback for live print output. Close the async worker pool with `await typhon.aclose()` before closing the event loop.

## Regular expressions

```python
import typhon_light as typhon

print(typhon.tre.findall(r"\d+", "a1 b22 c333"))  # ['1', '22', '333']

result = typhon.run('import re\nre.findall(r"\\d+", text)', 1_000_000,
                    inputs={"text": "a1 b22"})
assert result.ok, result.error
print(result.value)  # ['1', '22']
```

## Resource limits and documentation

The work budget (`serotonin`) is charged before operations. A script that exhausts its budget stops. Runs use a worker process by default, with host-side memory and time limits. See the reference for platform behavior and language differences.

- `typhon.get_language_prompt()` returns the supported language and built-ins for a script author or language model.
- [Typhon.md](Typhon.md) describes the language, TyphonRegex, host interface, worker processes, errors, and API in Russian.

Run the test suite from the repository root.

```sh
python -m unittest discover -s tests -t .
```

## Authorship and license

TyphonLight was created by Dmitry Moskvin (VBDUnit) for [Intergentum](https://github.com/VBDUnit/intergentum), a system for running swarms of AI agents. [Article about Intergentum on Habr (in Russian)](https://habr.com/ru/articles/1105070/)

Source code is licensed under the [Apache License 2.0](LICENSE). Documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
