from __future__ import annotations

from fnmatch import fnmatch

import pytest

pytest_plugins = ("pytester",)

_SKIPPED_NODE_IDS: set[str] = set()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--allow-skip",
        action="append",
        default=[],
        metavar="NODE_GLOB",
        help="Allow a skipped test/collection node matching this glob; repeatable.",
    )


def pytest_configure(config: pytest.Config) -> None:
    _SKIPPED_NODE_IDS.clear()


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.skipped:
        _SKIPPED_NODE_IDS.add(report.nodeid)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    if report.skipped:
        _SKIPPED_NODE_IDS.add(report.nodeid)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    allowed = session.config.getoption("--allow-skip")
    unexpected = sorted(
        node_id
        for node_id in _SKIPPED_NODE_IDS
        if not any(fnmatch(node_id, pattern) for pattern in allowed)
    )
    if not unexpected:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_sep("=", "unexpected skips")
        for node_id in unexpected:
            reporter.write_line(node_id)
        reporter.write_line("Declare intentional skips with --allow-skip NODE_GLOB.")
    if exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
