from __future__ import annotations

from pathlib import Path

import pytest


def test_skip_policy_fails_closed_and_accepts_explicit_glob(pytester: pytest.Pytester) -> None:
    pytester.makeconftest(Path(__file__).with_name("conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(
        test_intentional="""
        import pytest

        @pytest.mark.skip(reason="synthetic optional dependency")
        def test_optional_feature():
            pass
        """
    )

    rejected = pytester.runpytest("-q")
    assert rejected.ret is pytest.ExitCode.TESTS_FAILED
    rejected.stdout.fnmatch_lines(["*= unexpected skips =*", "*test_intentional.py::*"])

    accepted = pytester.runpytest(
        "-q",
        "--allow-skip",
        "*test_intentional.py::*",
    )
    assert accepted.ret is pytest.ExitCode.OK
