# Copyright (c) 2025 Basalte bv
#
# SPDX-License-Identifier: Apache-2.0

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml
from conftest import GIT, WINDOWS, add_commit, cmd, cmd_raises, yaml_editor

from west.commands import _outside_virtual_env_hint
from west.configuration import ConfigFile, Configuration


def _yaml_get_proj(mf: dict, projname: str):
    _l = [p for p in mf["manifest"]['projects'] if p["name"] == projname]
    assert len(_l) == 1
    return _l[0]


# The west command "test-extension" comes from the "west_update_tmpdir" fixture in conftest.py


def test_extension_commands_basic(west_update_tmpdir):
    # Test basic extension command loading and structure
    ext_output = cmd('test-extension')
    assert _EXPECTED_OUTPUT[0] == ext_output.strip()


_EXPECTED_OUTPUT = [
    'Testing test command 1',
    'ERROR: ext1 err log',
    'WARNING: ext1 wrn log',
    'ext1 inf log',  # inconsistency, see #999
    'DEBUG: ext1 dbg log',
    'TRACE: ext1 dbg_more log',
    'TRACE: ext1 dbg_extreme log',
]
_EXPECTED_OUTPUT_LEN = {
    '-q': 3,
    '': 4,
    '-v': 5,
    '-vv': 6,
    '-vvv': 7,
}


@pytest.mark.parametrize("level_arg", _EXPECTED_OUTPUT_LEN)
def test_extension_commands_logs(west_update_tmpdir, level_arg):
    ext_output = cmd(f'{level_arg} test-extension --test-logs')

    output_len = _EXPECTED_OUTPUT_LEN[level_arg]
    expected = "\n".join(_EXPECTED_OUTPUT[0:output_len] + [''])

    if output_len < 6:
        assert expected == ext_output
    else:  # west prints a lot more at these high levels
        assert expected in ext_output


def test_extension_commands_disabled(west_update_tmpdir):
    # Test that extension commands can be disabled via config
    cmd('config commands.allow_extensions false')
    err_info, _ = cmd_raises('test-extension', SystemExit)
    assert 'unknown command "test-extension"' in err_info.value.code


def test_extension_command_missing_file(west_update_tmpdir):
    # Test handling of extension commands with missing python files
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add broken extension command',
        files={
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/nonexistent.py
                    commands:
                      - name: broken-cmd
                        class: BrokenCommand
                        help: this will fail
                '''),
        },
    )

    cmd_raises('broken-cmd', FileNotFoundError)


def test_extension_command_invalid_yaml(west_update_tmpdir):
    # Test handling of invalid YAML in west-commands file
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add invalid yaml',
        files={
            'scripts/west-commands.yml': '[[[ this is not valid YAML at all',
        },
    )

    # Calling a built-in command should already fail
    _, err_msg = cmd_raises('help', SystemExit)
    assert 'could not load extension command(s)' in err_msg


def test_extension_command_invalid_schema(west_update_tmpdir):
    # Test handling of YAML that doesn't match the schema
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add invalid schema',
        files={
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - commands:
                      - name: bad-cmd
                '''),
        },
    )

    _, err_msg = cmd_raises('bad-cmd', SystemExit)
    assert 'could not load extension command(s)' in err_msg


def test_extension_command_missing_attribute(west_update_tmpdir):
    # Test handling of extension command with missing class attribute
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add python file without class',
        files={
            'scripts/no-class.py': textwrap.dedent('''\
                # This file doesn't have the expected class
                def some_function():
                    pass
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/no-class.py
                    commands:
                      - name: no-class-cmd
                        class: MissingClass
                        help: this will fail
                '''),
        },
    )

    _, err_msg = cmd_raises('no-class-cmd', SystemExit)
    assert 'no attribute MissingClass' in err_msg


def test_extension_command_constructor_error(west_update_tmpdir):
    # Test handling of extension command whose constructor raises an exception
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add command with broken constructor',
        files={
            'scripts/broken-ctor.py': textwrap.dedent('''\
                from west.commands import WestCommand
                class BrokenConstructor(WestCommand):
                    def __init__(self):
                        raise ValueError("Constructor intentionally broken")
                    def do_add_parser(self, parser_adder):
                        pass
                    def do_run(self, args, unknown):
                        pass
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/broken-ctor.py
                    commands:
                      - name: broken-ctor
                        class: BrokenConstructor
                        help: broken constructor
                '''),
        },
    )
    _, err_msg = cmd_raises('broken-ctor', SystemExit)
    assert 'command constructor threw an exception' in err_msg


def _add_import_error_command(west_update_tmpdir):
    # Add the extension command "import-error", which fails to import
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add file with import error',
        files={
            'scripts/import-error.py': textwrap.dedent('''\
                from nonexistent_module import something
                from west.commands import WestCommand
                class TestCommand(WestCommand):
                    pass
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/import-error.py
                    commands:
                      - name: import-error
                        class: TestCommand
                        help: import error
                '''),
        },
    )


def test_extension_command_import_error(west_update_tmpdir, monkeypatch):
    # Test handling of extension command with import errors
    _add_import_error_command(west_update_tmpdir)

    monkeypatch.delenv('VIRTUAL_ENV', raising=False)
    _, err_msg = cmd_raises('import-error', SystemExit)
    assert 'could not import' in err_msg
    assert "No module named 'nonexistent_module'" in err_msg
    # Check the absence of the virtual environment hint at its source:
    # looking for keywords in err_msg depends on its exact wording and
    # on the temporary paths it contains.
    assert _outside_virtual_env_hint() is None


def test_extension_command_import_error_outside_venv(west_update_tmpdir, monkeypatch, tmp_path):
    # Test the hint given for an import error when a virtual
    # environment is active but west is not running from it
    _add_import_error_command(west_update_tmpdir)

    # An active virtual environment west is not running from explains
    # why packages installed there cannot be imported.
    other_venv = tmp_path / 'other-venv'
    monkeypatch.setenv('VIRTUAL_ENV', str(other_venv))
    _, err_msg = cmd_raises('import-error', SystemExit)
    assert 'could not import' in err_msg
    assert f'virtual environment {other_venv}' in err_msg
    assert 'another instance of west' in err_msg
    assert 'activate it again' in err_msg

    # No such hint when west runs from the active virtual environment.
    monkeypatch.setenv('VIRTUAL_ENV', sys.prefix)
    _, err_msg = cmd_raises('import-error', SystemExit)
    assert 'could not import' in err_msg
    assert _outside_virtual_env_hint() is None


def test_extension_command_directory_escape(west_update_tmpdir):
    # Test that extension commands can't escape project directory
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add escaping west-commands file',
        files={
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: ../../zephyr/evil.py
                    commands:
                      - name: evil
                        class: Evil
                        help: escape attempt
                '''),
        },
    )

    _, err_msg = cmd_raises('evil', SystemExit)
    assert 'escapes project path' in err_msg


def test_extension_command_default_class_name(west_update_tmpdir):
    # Test that class name defaults to command name if not specified
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add command with default class name',
        files={
            'scripts/test.py': textwrap.dedent('''\
                from west.commands import WestCommand
                class mycommand(WestCommand):
                    def __init__(self):
                        super().__init__('mycommand', 'help text', 'description')
                    def do_add_parser(self, parser_adder):
                        return parser_adder.add_parser(self.name)
                    def do_run(self, args, unknown):
                        print('default class name works')
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/test.py
                    commands:
                      - name: mycommand
                        help: test default class name
                '''),
        },
    )

    ext_output = cmd('mycommand')
    assert 'default class name works' in ext_output


def test_extension_command_multiple_commands_same_file(west_update_tmpdir):
    # Test multiple commands defined in the same python file
    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'add multiple commands',
        files={
            'scripts/multi.py': textwrap.dedent('''\
                from west.commands import WestCommand

                class FirstCommand(WestCommand):
                    def __init__(self):
                        super().__init__('first', 'first help', 'first description')
                    def do_add_parser(self, parser_adder):
                        return parser_adder.add_parser(self.name)
                    def do_run(self, args, unknown):
                        print('first command')

                class SecondCommand(WestCommand):
                    def __init__(self):
                        super().__init__('second', 'second help', 'second description')
                    def do_add_parser(self, parser_adder):
                        return parser_adder.add_parser(self.name)
                    def do_run(self, args, unknown):
                        print('second command')
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                  - file: scripts/multi.py
                    commands:
                      - name: first
                        class: FirstCommand
                        help: first command help
                      - name: second
                        class: SecondCommand
                        help: second command help
                '''),
        },
    )

    ext_output = cmd('first')
    assert 'first command' in ext_output
    ext_output = cmd('second')
    assert 'second command' in ext_output


def test_call_imported_project_submanifest_commands_from_project_subdirectory(repos_tmpdir):
    # If net-tools imports mf_subdir/west.yml and that manifest declares
    # self: west-commands: scripts/west-commands.yml, then file paths in that
    # west-commands YAML are resolved relative to the imported manifest root.
    # The same paths must work whether a project is imported or initialized directly;
    # importing must never break anything.
    manifest_path = repos_tmpdir / 'repos' / 'zephyr'
    net_tools_path = repos_tmpdir / 'repos' / 'net-tools'

    MF_SUB_WEST_YML = textwrap.dedent(
        '''\
        manifest:
          self:
            west-commands: scripts/west-commands-from-subdir.yml
        '''
    )
    MF_SUB_COMMANDS_YML = textwrap.dedent(
        '''\
        west-commands:
          - file: test/west-commands/subdir_command.py
            commands:
              - name: imported-command-from-subdir
                class: ImportedCommandFromProjectSubdir
                help: imported extension help
        '''
    )
    MF_SUB_WEST_PY = textwrap.dedent(
        '''\
        from west.commands import WestCommand

        class ImportedCommandFromProjectSubdir(WestCommand):
            def __init__(self):
                super().__init__(
                    'imported-command-from-subdir',
                    'imported command from subdir help',
                    'imported command from subdir description',
                )

            def do_add_parser(self, parser_adder):
                return parser_adder.add_parser(self.name)

            def do_run(self, args, unknown):
                print('imported command from subdir works')
        '''
    )

    add_commit(
        net_tools_path,
        'add imported submanifest extension command',
        files={
            'mf_subdir/west.yml': MF_SUB_WEST_YML,
            'mf_subdir/scripts/west-commands-from-subdir.yml': MF_SUB_COMMANDS_YML,
            'mf_subdir/test/west-commands/subdir_command.py': MF_SUB_WEST_PY,
        },
    )

    with yaml_editor(manifest_path / 'west.yml') as mf:
        net_tools_project = next(p for p in mf['manifest']['projects'] if p['name'] == 'net-tools')
        net_tools_project['import'] = 'mf_subdir/west.yml'
    subprocess.check_call(
        [
            GIT,
            '-C',
            str(manifest_path),
            'commit',
            '-m',
            'import mf_subdir/west.yml',
            'west.yml',
        ]
    )

    workspace = repos_tmpdir / 'workspace'
    cmd(['init', '-m', str(manifest_path), str(workspace)])
    cmd('update', cwd=workspace)

    # First, make sure extensions work fine without imports. Otherwise
    # the next assert covers too much code at once which makes failures
    # difficult to interpret.
    ext_output = cmd('test-extension', cwd=workspace)
    assert 'Testing test command 1' in ext_output, 'No-import extension failed'

    ext_output = cmd('imported-command-from-subdir', cwd=workspace)
    assert 'imported command from subdir works' in ext_output


def test_call_imported_project_submanifest_commands_from_project_subdirectory_special_chars(
    repos_tmpdir,
):
    # Same as the forward-slash test above, but use non-portable separators in
    # the manifest file paths. See test_list_special_chars() in test_project.py
    # for what is going on, and #961 for why this approach was chosen.
    manifest_path = repos_tmpdir / 'repos' / 'zephyr'
    net_tools_path = repos_tmpdir / 'repos' / 'net-tools'

    _WEIRD_CMDS_PATH = r'scripts/\winsubA\\\west-commands-from-subdir-windows.yml'
    MF_SUB_WEST_YML = textwrap.dedent(
        f'''\
        manifest:
          self:
            west-commands: {_WEIRD_CMDS_PATH}
        '''
    )
    _WEIRD_EXT_PATH = r'test\\/winsubB\\\west-commands\subdir_command_windows.py'
    MF_SUB_COMMANDS_YML = textwrap.dedent(
        f'''\
        west-commands:
          - file: {_WEIRD_EXT_PATH}
            commands:
              - name: imported-command-from-subdir-windows
                class: ImportedCommandFromProjectSubdirWindows
                help: imported command from subdir with windows paths help
        '''
    )
    MF_SUB_WEST_PY = textwrap.dedent(
        '''\
        from west.commands import WestCommand

        class ImportedCommandFromProjectSubdirWindows(WestCommand):
            def __init__(self):
                super().__init__(
                    'imported-command-from-subdir-windows',
                    'imported command from subdir with windows paths help',
                    'imported command from subdir with windows paths description',
                )

            def do_add_parser(self, parser_adder):
                return parser_adder.add_parser(self.name)

            def do_run(self, args, unknown):
                print('imported command from subdir with windows paths works')
        '''
    )

    add_commit(
        net_tools_path,
        'add imported submanifest extension command with windows paths',
        files={
            Path('mf_subdir') / 'west.yml': MF_SUB_WEST_YML,
            Path('mf_subdir') / _WEIRD_CMDS_PATH: MF_SUB_COMMANDS_YML,
            Path('mf_subdir') / _WEIRD_EXT_PATH: MF_SUB_WEST_PY,
        },
    )

    with yaml_editor(manifest_path / 'west.yml') as mf:
        net_tools_project = next(p for p in mf['manifest']['projects'] if p['name'] == 'net-tools')
        net_tools_project['import'] = r'mf_subdir/west.yml'
    subprocess.check_call(
        [
            GIT,
            '-C',
            str(manifest_path),
            'commit',
            '-m',
            'import mf_subdir\\west.yml',
            'west.yml',
        ]
    )

    workspace = repos_tmpdir / 'workspace'
    cmd(['init', '-m', str(manifest_path), str(workspace)])
    # The imported submanifest contains non-POSIX paths. Rather than
    # normalizing them, west requires an explicit opt-in to accept
    # them unchanged. See #961.
    cmd(['config', 'manifest.allow-non-posix-paths', 'true'], cwd=workspace)
    cmd('update', cwd=workspace)

    # First, make sure extensions work fine without imports. Otherwise
    # the next assert covers too much code at once which makes failures
    # difficult to interpret.
    ext_output = cmd('test-extension', cwd=workspace)
    assert 'Testing test command 1' in ext_output, 'No-import extension failed.'

    ext_output = cmd('imported-command-from-subdir-windows', cwd=workspace)
    assert 'imported command from subdir with windows paths works' in ext_output

    # Check how west-commands: gets printed back in `west manifest --resolve`
    _resolved_mf = cmd(['manifest', '--resolve'], cwd=workspace)
    resolved_mf = yaml.safe_load(_resolved_mf)
    net_tools = _yaml_get_proj(resolved_mf, "net-tools")
    # Manifest path data is never normalized on any operating system;
    # the imported west-commands path is only adjusted with a plain
    # string prefix, which preserves the raw value. See #961.
    assert net_tools["west-commands"][1] == r'mf_subdir/' + _WEIRD_CMDS_PATH


def test_extension_special_chars(west_update_tmpdir):
    # Test the handling of backslashes and duplicate separators in
    # west-commands path data: it must round-trip identically
    # through 'west manifest --resolve' on every operating system.
    # See #961.

    ext_proj = 'net-tools'
    ext_proj_p = Path(ext_proj)

    # This test intentionally uses non-POSIX paths in the manifest.
    # Rather than normalizing them, west requires an explicit opt-in
    # to accept them unchanged. See #961.
    cmd('config manifest.allow-non-posix-paths true')

    # Rename scripts/test.py to something strange.
    # The actual location is purposely different on Windows
    weird_ext_py = r'scripts///win subdir\\\test.py'
    with yaml_editor(ext_proj_p / 'scripts' / 'west-commands.yml') as cmds:
        assert cmds["west-commands"][0]["file"] == 'scripts/test.py'
        cmds["west-commands"][0]["file"] = weird_ext_py
    if WINDOWS:
        (ext_proj_p / 'scripts' / 'win subdir').mkdir()
    (ext_proj_p / 'scripts' / 'test.py').rename(ext_proj_p / weird_ext_py)

    # Just for the logs
    subprocess.check_call([GIT, '-C', ext_proj, 'add', weird_ext_py])
    print(cmd('diff --manifest'))

    # Does the extension still work
    ext_output = cmd('test-extension')
    assert 'Testing test command 1' in ext_output

    # Now also rename the project's 'scripts/west-commands.yml' to something strange
    weird_cmds = r'scripts///win subdir\\\w-cmds.yml'
    with yaml_editor('zephyr/west.yml') as _mf:
        _ext_p_yml = _yaml_get_proj(_mf, ext_proj)
        assert _ext_p_yml["west-commands"] == 'scripts/west-commands.yml'
        _ext_p_yml["west-commands"] = weird_cmds
    (ext_proj_p / 'scripts' / 'west-commands.yml').rename(ext_proj_p / weird_cmds)

    # Just for the logs
    subprocess.check_call([GIT, '-C', ext_proj, 'add', weird_cmds])
    print(cmd('diff --manifest'))

    # Does the extension still work
    ext_output = cmd('test-extension')
    assert 'Testing test command 1' in ext_output

    # Test how west-commands gets printed back in `west manifest --resolve`
    resolved_mf = cmd('manifest --resolve')
    resolved_mf = yaml.safe_load(resolved_mf)
    ext_proj_yaml = _yaml_get_proj(resolved_mf, ext_proj)
    assert ext_proj_yaml["west-commands"] == weird_cmds

    ######  self: west-commands #####

    # self: west-commands: follows a slightly different code path.
    # Move the extension away from the project and into self.
    Path('zephyr', 'scripts').mkdir()
    if WINDOWS:
        Path('zephyr', 'scripts', 'win subdir').mkdir()
    (ext_proj_p / weird_ext_py).rename(Path('zephyr', weird_ext_py))

    (ext_proj_p / weird_cmds).rename(Path('zephyr', weird_cmds))

    # The extension is now missing from ext_proj. That's OK, it's supported.
    with yaml_editor('zephyr/west.yml') as _mf:
        _mf["manifest"]["self"]["west-commands"] = weird_cmds

    ext_output = cmd('test-extension')
    assert 'Testing test command 1' in ext_output

    # Test how west-commands gets printed back in `west manifest --resolve`
    resolved_mf = cmd('manifest --resolve')
    resolved_mf = yaml.safe_load(resolved_mf)
    assert resolved_mf["manifest"]["self"]["west-commands"] == weird_cmds


def test_extension_non_posix_paths(west_update_tmpdir):
    # west-commands.yml "file:" values, which map extension commands to
    # the python files they are defined in, are subject to the same
    # non-POSIX path rules as manifest path data. See #961.

    net_tools_path = west_update_tmpdir / 'net-tools'
    add_commit(
        net_tools_path,
        'move extension command python file to a non-POSIX path',
        files={
            r'weird\name.py': textwrap.dedent('''\
                from west.commands import WestCommand

                class TestExtension(WestCommand):
                    def __init__(self):
                        super().__init__('test-extension',
                                         description='description of test extension')

                    def do_add_parser(self, parser_adder):
                        return parser_adder.add_parser(self.name)

                    def do_run(self, args, ignored):
                        print('Testing test command 1')
                '''),
            'scripts/west-commands.yml': textwrap.dedent('''\
                west-commands:
                - file: weird\\name.py
                  commands:
                  - name: test-extension
                    class: TestExtension
                    help: test-extension-help
                '''),
        },
    )

    # By default, loading the extension commands fails.
    _, err_msg = cmd_raises('help', SystemExit)
    assert 'is not a POSIX-style path' in err_msg

    # The west application cannot be used to allow the path: broken
    # extension specs prevent every west command from running,
    # including 'west config'. Set the configuration option directly
    # instead, the way a hand edit of the workspace config would.
    config = Configuration(topdir=Path(west_update_tmpdir))
    config.set('manifest.allow-non-posix-paths', 'true', configfile=ConfigFile.LOCAL)

    # With the configuration option set, the path is accepted and the
    # extension command works.
    ext_output = cmd('test-extension')
    assert 'Testing test command 1' in ext_output
