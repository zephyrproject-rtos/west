# Copyright (c) 2021, Nordic Semiconductor ASA

import logging

import pytest

from west.commands import Verbosity, WestCommand, WestLogHandler, forward_logging_to_west

gv = WestCommand._parse_git_version


def test_parse_git_version():
    # White box test for git parsing behavior.
    assert gv(b'git version 2.25.1\n') == (2, 25, 1)
    assert gv(b'git version 2.28.0.windows.1\n') == (2, 28, 0)
    assert gv(b'git version 2.24.3 (Apple Git-128)\n') == (2, 24, 3)
    assert gv(b'git version 2.29.GIT\n') == (2, 29)
    assert gv(b'not a git version') is None


class WestCommandImpl(WestCommand):
    def do_add_parser(self):
        pass

    def do_run(self):
        pass


cmd = WestCommandImpl(name="x", help="y", description="z")

TEST_STR = "This is some test string"
COL_RED = "\x1b[91m"
COL_YELLOW = "\x1b[93m"
COL_OFF = "\x1b[0m"

EXPECTED_LOG_DEBUG = f'DEBUG: {TEST_STR}\n'
EXPECTED_LOG_DEFAULT = f'{TEST_STR}\n'
EXPECTED_LOG_WARNING = f'{COL_YELLOW}WARNING: {TEST_STR}\n{COL_OFF}'
EXPECTED_LOG_ERROR = f'{COL_RED}ERROR: {TEST_STR}\n{COL_OFF}'
EXPECTED_LOG_FATAL_ERROR = f'{COL_RED}FATAL ERROR: {TEST_STR}\n{COL_OFF}'

TEST_CASES_LOG = [
    # max_log_level, log_cmd, expected_stdout, expected_stderr
    (Verbosity.DBG_EXTREME, cmd.dbg, EXPECTED_LOG_DEBUG, ''),
    (Verbosity.DBG_EXTREME, cmd.inf, EXPECTED_LOG_DEFAULT, ''),
    (Verbosity.DBG_EXTREME, cmd.wrn, '', EXPECTED_LOG_WARNING),
    (Verbosity.DBG_EXTREME, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.DBG_MORE, cmd.dbg, EXPECTED_LOG_DEBUG, ''),
    (Verbosity.DBG_MORE, cmd.inf, EXPECTED_LOG_DEFAULT, ''),
    (Verbosity.DBG_MORE, cmd.wrn, '', EXPECTED_LOG_WARNING),
    (Verbosity.DBG_MORE, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.DBG, cmd.dbg, EXPECTED_LOG_DEBUG, ''),
    (Verbosity.DBG, cmd.inf, EXPECTED_LOG_DEFAULT, ''),
    (Verbosity.DBG, cmd.wrn, '', EXPECTED_LOG_WARNING),
    (Verbosity.DBG, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.INF, cmd.dbg, '', ''),
    (Verbosity.INF, cmd.inf, EXPECTED_LOG_DEFAULT, ''),
    (Verbosity.INF, cmd.wrn, '', EXPECTED_LOG_WARNING),
    (Verbosity.INF, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.WRN, cmd.dbg, '', ''),
    (Verbosity.WRN, cmd.inf, '', ''),
    (Verbosity.WRN, cmd.wrn, '', EXPECTED_LOG_WARNING),
    (Verbosity.WRN, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.ERR, cmd.dbg, '', ''),
    (Verbosity.ERR, cmd.inf, '', ''),
    (Verbosity.ERR, cmd.wrn, '', ''),
    (Verbosity.ERR, cmd.err, '', EXPECTED_LOG_ERROR),
    (Verbosity.QUIET, cmd.dbg, '', ''),
    (Verbosity.QUIET, cmd.inf, '', ''),
    (Verbosity.QUIET, cmd.wrn, '', ''),
    (Verbosity.QUIET, cmd.err, '', ''),
]


@pytest.mark.parametrize("test_case", TEST_CASES_LOG)
def test_log(capsys, test_case):
    max_log_level, log_cmd, exp_out, exp_err = test_case
    cmd.verbosity = max_log_level
    log_cmd(TEST_STR)
    captured = capsys.readouterr()
    stdout = captured.out
    stderr = captured.err
    assert stderr == exp_err
    assert stdout == exp_out


def test_dbg_log(capsys):
    # Yes, you can call: dbg(..., level=ERR). But please don't?
    for logs_vrb in Verbosity:
        cmd.verbosity = logs_vrb
        for stmt_vrb in Verbosity:
            log_msg = f"L_V={logs_vrb}, S_V={stmt_vrb}"
            cmd.dbg(log_msg, level=stmt_vrb)
            captured = capsys.readouterr()
            stdout = captured.out
            stderr = captured.err

            assert stderr == ''  # dbg(..., level=ERR) is not err(...)
            if logs_vrb < stmt_vrb:
                assert stdout == ''
            else:
                expected = stmt_vrb._line_prefix + log_msg + '\n'
                assert expected == stdout


TEST_CASES_DIE = [
    # max_log_level, exp_out, exp_err, exp_exit, exp_exc
    (
        Verbosity.DBG_EXTREME,
        '',
        EXPECTED_LOG_FATAL_ERROR,
        None,
        RuntimeError('die with -vvv or more shows a stack trace. exit_code argument is ignored.'),
    ),
    (Verbosity.DBG_MORE, '', EXPECTED_LOG_FATAL_ERROR, SystemExit(1), None),
    (Verbosity.DBG, '', EXPECTED_LOG_FATAL_ERROR, SystemExit(1), None),
    (Verbosity.INF, '', EXPECTED_LOG_FATAL_ERROR, SystemExit(1), None),
    (Verbosity.WRN, '', EXPECTED_LOG_FATAL_ERROR, SystemExit(1), None),
    (Verbosity.ERR, '', EXPECTED_LOG_FATAL_ERROR, SystemExit(1), None),
    (Verbosity.QUIET, '', '', SystemExit(1), None),
]


@pytest.mark.parametrize("test_case", TEST_CASES_DIE)
def test_die(capsys, test_case):
    max_log_level, exp_out, exp_err, exp_exit, exp_exc = test_case
    cmd.verbosity = max_log_level

    if exp_exit:
        with pytest.raises(SystemExit) as exit_info:
            cmd.die(TEST_STR)
        assert exit_info.type is type(exp_exit)
        assert exit_info.value.code == exp_exit.code
    if exp_exc:
        with pytest.raises(Exception) as exc_info:
            cmd.die(TEST_STR)
        assert type(exc_info.value) is type(exp_exc)
        assert str(exc_info.value) == str(exp_exc)

    captured = capsys.readouterr()
    stdout = captured.out
    stderr = captured.err
    assert stderr == exp_err
    assert stdout == exp_out


EXPECTED_LOG_TRACE = f'TRACE: {TEST_STR}\n'

TEST_CASES_FWD_LOG = [
    # py_level, min_verbosity, exp_out, exp_err
    (1, Verbosity.DBG_EXTREME, EXPECTED_LOG_TRACE, ''),
    (logging.DEBUG, Verbosity.DBG, EXPECTED_LOG_DEBUG, ''),
    (logging.INFO, Verbosity.INF, EXPECTED_LOG_DEFAULT, ''),
    (logging.WARNING, Verbosity.WRN, '', EXPECTED_LOG_WARNING),
    (logging.ERROR, Verbosity.ERR, '', EXPECTED_LOG_ERROR),
    (logging.CRITICAL, Verbosity.ERR, '', EXPECTED_LOG_ERROR),
]


@pytest.mark.parametrize('py_level,min_verbosity,exp_out,exp_err', TEST_CASES_FWD_LOG)
def test_forward_logging_matrix(capsys, py_level, min_verbosity, exp_out, exp_err):
    logger_name = 'test_west_forward_logging_matrix'
    logger = logging.getLogger(logger_name)
    logger.propagate = False

    for verbosity in Verbosity:
        logger.handlers.clear()
        local_cmd = WestCommandImpl(name='x', help='y', description='z', verbosity=verbosity)
        try:
            forward_logging_to_west(local_cmd, logger_name)
            # Discard the debug message emitted by _fwd_logger itself.
            capsys.readouterr()
            logger.log(py_level, TEST_STR)
            captured = capsys.readouterr()
            if verbosity >= min_verbosity:
                assert captured.out == exp_out
                assert captured.err == exp_err
            else:
                assert captured.out == ''
                assert captured.err == ''
        finally:
            logger.handlers.clear()


@pytest.mark.parametrize('test_case', TEST_CASES_DIE)
def test_forward_logging_above_critical_dies(capsys, test_case):
    max_log_level, exp_out, exp_err, exp_exit, exp_exc = test_case
    logger_name = 'test_west_forward_logging_die'
    logger = logging.getLogger(logger_name)
    logger.handlers.clear()
    logger.propagate = False
    local_cmd = WestCommandImpl(name='x', help='y', description='z', verbosity=max_log_level)

    try:
        forward_logging_to_west(local_cmd, [logger_name])
        capsys.readouterr()
        if exp_exit:
            with pytest.raises(SystemExit) as exit_info:
                logger.log(logging.CRITICAL + 1, TEST_STR)
            assert exit_info.value.code == exp_exit.code
        if exp_exc:
            with pytest.raises(RuntimeError) as exc_info:
                logger.log(logging.CRITICAL + 1, TEST_STR)
            assert str(exc_info.value) == str(exp_exc)
        captured = capsys.readouterr()
        assert captured.out == exp_out
        assert captured.err == exp_err
    finally:
        logger.handlers.clear()


def test_forward_logging_existing_handlers(capsys):
    logger_name = 'test_west_forward_logging_existing'
    logger = logging.getLogger(logger_name)
    logger.handlers.clear()
    logger.propagate = False

    first_cmd = WestCommandImpl(name='first', help='h', description='d', verbosity=Verbosity.DBG)
    second_cmd = WestCommandImpl(name='second', help='h', description='d', verbosity=Verbosity.DBG)

    try:
        # Non-WestLogHandler already attached: logged at DBG, new handler still added.
        null_handler = logging.NullHandler()
        logger.addHandler(null_handler)
        forward_logging_to_west(first_cmd, logger_name)
        captured = capsys.readouterr()
        assert f"DEBUG: logger('{logger_name}') already had handler:" in captured.out
        assert f'DEBUG: forwarded to WestLogHandler(first). propagate={logger.propagate}' in (
            captured.out
        )
        assert captured.err == ''

        # Forwarding again to the same command prints an error and is ignored.
        forward_logging_to_west(first_cmd, logger_name)
        captured = capsys.readouterr()
        assert f"logger('{logger_name}') was already forwarded to WestLogHandler(first)!" in (
            captured.err
        )
        assert sum(isinstance(h, WestLogHandler) for h in logger.handlers) == 1

        # Forwarding to a different command logs the existing WestLogHandler at DBG and attaches.
        forward_logging_to_west(second_cmd, [logger_name])
        captured = capsys.readouterr()
        assert (
            f"DEBUG: logger('{logger_name}') already had handler: WestLogHandler(first)"
            in captured.out
        )
        assert sum(isinstance(h, WestLogHandler) for h in logger.handlers) == 2
    finally:
        logger.handlers.clear()
