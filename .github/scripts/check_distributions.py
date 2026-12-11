# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Install and exercise each distribution outside the repository."""

from importlib.metadata import distribution
from importlib.resources import files
from pathlib import Path
import os
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import venv


REPOSITORY = Path(__file__).resolve().parents[2]


def check_installed():
    import typhon_light as typhon

    installed = distribution("typhonlight")
    assert installed.version == typhon.__version__, installed.version
    assert not installed.requires, installed.requires
    assert Path(typhon.__file__).resolve().is_relative_to(
        Path(sysconfig.get_path("purelib")).resolve()
    ), typhon.__file__
    docs = files(typhon).joinpath("docs")
    for name in ("README.md", "README_RU.md", "Typhon.md", "LICENSE"):
        assert docs.joinpath(name).read_text(encoding="utf-8") == (
            REPOSITORY / name
        ).read_text(encoding="utf-8"), name

    result = typhon.run("sum(x * x for x in values)", 1_000_000,
                        inputs={"values": [2, 3, 5]})
    assert result.ok, result.error
    assert result.value == 38, result.value

    result = typhon.run("while True:\n    pass", 100_000)
    assert result.error is not None, result
    assert result.error.kind == typhon.ErrorKind.BURNOUT, result.error


def check_distributions(directory):
    wheel, = directory.resolve().glob("*.whl")
    sdist, = directory.resolve().glob("*.tar.gz")
    for artifact in (wheel, sdist):
        print(f"Checking {artifact.name}", flush=True)
        with TemporaryDirectory(prefix="typhon-install-") as temporary:
            work = Path(temporary)
            env = work / "venv"
            venv.create(env, with_pip=True)
            python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            subprocess.run([python, "-m", "pip", "install", "--no-deps", artifact],
                           cwd=work, check=True)
            subprocess.run([python, "-m", "pip", "check"], cwd=work, check=True)
            subprocess.run([python, "-I", Path(__file__).resolve(), "--installed"],
                           cwd=work, check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--installed"]:
        check_installed()
    else:
        check_distributions(Path(sys.argv[1]))
