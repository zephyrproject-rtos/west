# Copyright 2018 Open Source Foundries Limited.
#
# SPDX-License-Identifier: Apache-2.0

'''Miscellaneous utilities.'''

import functools
import os
import shlex
import textwrap
from collections.abc import Iterable
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import yaml

try:
    from yaml import CSafeLoader as SafeLoader
except ImportError:
    from yaml import SafeLoader  # type: ignore

# What west's APIs accept for paths.
#
# Here, os.PathLike objects should return str from their __fspath__
# methods, not bytes. We could try to do something like the approach
# taken in https://github.com/python/mypy/issues/5264 to annotate that
# as os.PathLike[str] if TYPE_CHECKING and plain os.PathLike
# otherwise, but it doesn't seem worth it.
PathType = str | os.PathLike

WEST_DIR = '.west'


def escapes_directory(path: PathType, directory: PathType) -> bool:
    '''Returns True if `path` escapes parent directory `directory`.

    :param path: path to check is inside `directory`
    :param directory: parent directory to check

    Verifies `path` is inside of `directory`, after resolving
    both.'''
    path_resolved = Path(path).resolve()
    dir_resolved = Path(directory).resolve()
    try:
        path_resolved.relative_to(dir_resolved)
        ret = False
    except ValueError:
        ret = True
    return ret


@functools.cache
def _load_yaml_cached(path: str) -> Any:
    # Do not modify the returned object, it is shared by all callers.
    # Only use this for files which do not change while west is running.
    with open(path, encoding='utf-8') as f:
        return yaml.load(f, Loader=SafeLoader)


def quote_sh_list(cmd: Iterable[str | os.PathLike]) -> str:
    '''Transform a command from list into shell string form.'''
    return ' '.join(shlex.quote(str(s)) for s in cmd)


def wrap(text: str, indent: str) -> list[str]:
    '''Convenience routine for wrapping text to a consistent indent.'''
    return textwrap.wrap(text, initial_indent=indent, subsequent_indent=indent)


class WestNotFound(RuntimeError):
    '''Neither the current directory nor any parent has a west workspace.'''


def west_dir(start: PathType | None = None) -> str:
    '''Returns the absolute path of the workspace's .west directory.

    Starts the search from the start directory, and goes to its
    parents. If the start directory is not specified, the current
    directory is used.

    Raises WestNotFound if no .west directory is found.
    '''
    return os.path.join(west_topdir(start), WEST_DIR)


def west_topdir(start: PathType | None = None, fall_back: bool = True) -> str:
    '''
    Like west_dir(), but returns the path to the parent directory of the .west/
    directory instead, where project repositories are stored
    '''
    cur_dir = Path(start or os.getcwd())

    while True:
        if (cur_dir / WEST_DIR).is_dir():
            return os.fspath(cur_dir)

        parent_dir = cur_dir.parent
        if cur_dir == parent_dir:
            # At the root. Should we fall back?
            if fall_back and os.environ.get('ZEPHYR_BASE'):
                return west_topdir(os.environ['ZEPHYR_BASE'], fall_back=False)
            else:
                raise WestNotFound(
                    'Could not find a west workspace in this or any parent directory'
                )
        cur_dir = parent_dir


def expand_path(path: PathType) -> Path:
    '''Returns an expanded path for the provided path-like argument.'''
    return Path(path).expanduser()


def is_posix_style_path(path: str) -> bool:
    '''Returns True if `path` is a POSIX-style path.

    :param path: path to check

    Windows path syntax is a superset of the POSIX one: the
    flavors parse path components identically, but Windows also
    recognizes backslash separators, drive letters, and leading
    "//" anchors. Parsing `path` with both flavors therefore
    agrees exactly when the path contains none of that
    Windows-only syntax, i.e. when it means the same thing on
    every operating system.

    A single leading '/' is dropped first: it means the same
    thing everywhere, but the flavors write a root differently
    ('/' on POSIX, '\\' on Windows), and a path with a second
    leading slash retains a root and still disagrees. A lone
    drive letter like "C:" parses identically and is rejected
    explicitly.

    Windows-reserved characters like '?' are not rejected:
    Windows parses them the same way and only errors during
    resolution, and we primarily consider POSIX paths.
    '''
    path = path.removeprefix('/')

    if PureWindowsPath(path).drive:
        # Windows drive letter ('C:foo', 'C:/foo', 'C:', ...)
        return False

    return PurePosixPath(path).parts == PureWindowsPath(path).parts
