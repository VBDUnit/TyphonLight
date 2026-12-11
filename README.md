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

## How Typhon limits resource use

An untrusted script can tie up a CPU with an endless loop or exhaust memory with a single expensive operation. Typhon estimates the cost of work up front. Before each run, the host sets a supply of serotonin (`serotonin`), the interpreter’s “calming hormone”. This is one work budget shared across all stages, from source text to result.

The lexer spends serotonin as it reads characters and emits tokens, the parser as it builds the syntax tree, and the interpreter as it evaluates expressions and executes each loop iteration. Each such step costs at least one unit. Typhon calls this charge *stress*. The charge increases with the potential cost of the operation. For example, parsing an expression costs more as its nesting gets deeper. If the remaining budget cannot cover a step, Typhon stops the run before taking that step.

By default, the script runs in a separate worker process. The reference describes the additional host-side memory and time limits and how they vary by platform.

## Reference

- `typhon.get_language_prompt()` returns the supported language and built-ins for a script author or language model.
- [Typhon.md](Typhon.md) describes the language, TyphonRegex, host interface, worker processes, errors, and API in Russian.

After installation with pip, use the Python standard library to read the bundled `README.md`, `README_RU.md`, and `Typhon.md` files.

```python
from importlib.resources import files

reference = files("typhon_light").joinpath("docs", "Typhon.md").read_text(encoding="utf-8")
```

## Tests

Run the test suite from the repository root.

```sh
python -m unittest discover -s tests -t .
```

## Authorship and license

TyphonLight was created by Dmitry Moskvin (VBDUnit) for [Intergentum](https://github.com/VBDUnit/intergentum), a system for running swarms of AI agents. [Article about Intergentum on Habr (in Russian)](https://habr.com/ru/articles/1105070/)

Source code is licensed under the [Apache License 2.0](LICENSE). Documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
