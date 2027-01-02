#!/usr/bin/python
# -*- coding: utf-8 -*-

"""
Ansible module to synchronize directories using the dirsync library.

This module synchronizes a source directory to a destination directory in a
manner comparable to a simplified rsync workflow. It supports optional include
and exclude regex filters and allows selected dirsync runtime flags to be
passed through the ``arguments`` parameter.
"""

# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, division, print_function

import collections
import logging
import os
import traceback
from typing import Any, Deque, Dict, List, Optional, Tuple

from ansible.module_utils.basic import AnsibleModule, missing_required_lib
from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish

try:
    import dirsync
except ImportError:
    HAS_DIRSYNC = False
    DIRSYNC_IMPORT_ERROR = traceback.format_exc()
else:
    HAS_DIRSYNC = True
    DIRSYNC_IMPORT_ERROR = None

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
---
module: sync_directory
version_added: "1.1.0"
author:
  - "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"

short_description: Synchronize directories in a way similar to rsync.

description:
  - Synchronize a source directory to a destination directory by using the
    Python C(dirsync) library.
  - Supports optional include and exclude regex filters.
  - Supports a subset of dirsync runtime options via the O(arguments) parameter.

requirements:
  - dirsync

attributes:
  check_mode:
    description: Can run in check_mode and return changed status prediction without modifying target.
    support: full
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode.
    support: none
  platform:
    description: Target OS/families that can be operated against.
    support: full
    platforms: posix

notes:
  - In check mode nothing is copied; the module predicts the change with dirsync's own comparison
    (new files and directories, newer source files, and with O(arguments.purge) extra files in the destination).
  - The source directory must exist; the destination directory too, unless O(arguments.create=true).
  - Permissions of existing destination files and directories are not touched; copied files take
    the mode of their source.
  - The module fails when dirsync reports errors in copying, updating or purging files.

options:
  source_directory:
    description:
      - Source directory that should be synchronized.
    type: path
    required: true

  destination_directory:
    description:
      - Destination directory that should receive synchronized content.
    type: path
    required: true

  arguments:
    description:
      - Dictionary with selected dirsync runtime options.
    type: dict
    required: false
    suboptions:
      create:
        description:
          - Create the destination directory (and missing subdirectories) if it does not exist.
        type: bool
        required: false
        default: false
      verbose:
        description:
          - Enable verbose dirsync logging.
        type: bool
        required: false
        default: false
      purge:
        description:
          - Remove files from the destination that no longer exist in the source.
        type: bool
        required: false
        default: false

  include_pattern:
    description:
      - List of regex fragments used to include matching paths.
      - The fragments are combined into a single regex passed to dirsync.
      - Paths are relative to the source directory. A path matching an include pattern
        is copied even if it also matches O(exclude_pattern).
    type: list
    elements: str
    required: false

  exclude_pattern:
    description:
      - List of regex fragments used to exclude matching paths.
      - The fragments are combined into a single regex passed to dirsync.
      - Paths are relative to the source directory, for example C(\.log$) or C(^cache/).
    type: list
    elements: str
    required: false
"""

EXAMPLES = r"""
- name: Synchronize /opt/server/data to /opt/data
  bodsch.core.sync_directory:
    source_directory: /opt/server/data
    destination_directory: /opt/data
    arguments:
      verbose: true
      purge: false

- name: Synchronize only JSON files
  bodsch.core.sync_directory:
    source_directory: /opt/server/data
    destination_directory: /opt/data
    include_pattern:
      - '\.json$'

- name: Exclude cache and temporary files
  bodsch.core.sync_directory:
    source_directory: /opt/server/data
    destination_directory: /opt/data
    exclude_pattern:
      - '/cache/'
      - '\.tmp$'

- name: Validate sync parameters in check mode
  bodsch.core.sync_directory:
    source_directory: /opt/server/data
    destination_directory: /opt/data
  check_mode: true
"""

RETURN = r"""
changed:
  description:
    - Indicates whether synchronization changed the destination directory.
  returned: always
  type: bool
  sample: true

failed:
  description:
    - Indicates whether the module execution failed.
  returned: always
  type: bool
  sample: false

msg:
  description:
    - Human-readable module status message.
  returned: always
  type: str
  sample: "The directories were successfully synchronized."
"""

# ---------------------------------------------------------------------------------------


class TailLogHandler(logging.Handler):
    """
    Logging handler that stores formatted log records in a bounded queue.
    """

    def __init__(self, log_queue: Deque[str]) -> None:
        """
        Initialize the handler with a queue that receives formatted log messages.

        Args:
            log_queue: Bounded queue used to store log lines.
        """
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        """
        Append the formatted log record to the internal queue.

        Args:
            record: Log record emitted by the logger.
        """
        self.log_queue.append(self.format(record))


class TailLogger(object):
    """
    Small helper that captures the last N log lines from a logger.
    """

    def __init__(self, maxlen: int) -> None:
        """
        Create a bounded in-memory log buffer.

        Args:
            maxlen: Maximum number of log lines to retain.
        """
        self._log_queue: Deque[str] = collections.deque(maxlen=maxlen)
        self._log_handler = TailLogHandler(self._log_queue)

    def contents(self) -> str:
        """
        Return all buffered log lines as a single string.

        Returns:
            str: Joined log output separated by newlines.
        """
        return "\n".join(self._log_queue)

    @property
    def log_handler(self) -> TailLogHandler:
        """
        Return the logging handler used to capture log messages.

        Returns:
            TailLogHandler: Handler instance connected to the internal queue.
        """
        return self._log_handler


class Sync(object):
    """
    Synchronize two directories by using the dirsync library.

    The public API of the class is intentionally small. Parameter parsing and
    synchronization orchestration are exposed through C(run()), while internal
    helpers handle logger setup, pattern normalization, argument construction,
    and result parsing.
    """

    def __init__(self, module: AnsibleModule) -> None:
        """
        Initialize the sync wrapper from the Ansible module parameters.

        Args:
            module: Active Ansible module instance.
        """
        self.module = module

        self.source_directory: str = module.params.get("source_directory")
        self.destination_directory: str = module.params.get("destination_directory")
        self.arguments: Optional[Dict[str, Any]] = module.params.get("arguments")
        self.include_pattern: Optional[List[str]] = module.params.get("include_pattern")
        self.exclude_pattern: Optional[List[str]] = module.params.get("exclude_pattern")

    def run(self) -> Dict[str, Any]:
        """
        Execute the directory synchronization workflow.

        Returns:
            dict: Result dictionary containing C(changed), C(failed), and C(msg).
        """
        failed = False
        changed = False
        msg = "The directories are already synchronized."

        validation_error = self._validate_directories()
        if validation_error is not None:
            return validation_error

        if self.module.check_mode:
            changed = self._predict_changes()
            return {
                "failed": False,
                "changed": changed,
                "msg": "Check mode: the directories would be synchronized."
                if changed else "The directories are already synchronized.",
            }

        include_pattern = self._build_filter_pattern(self.include_pattern)
        exclude_pattern = self._build_filter_pattern(self.exclude_pattern)

        # The dirsync report has at most 13 lines; keep some error lines before it.
        tail = TailLogger(30)
        logger = logging.getLogger("dirsync")
        handler = tail.log_handler
        formatter = logging.Formatter("%(message)s")
        handler.setFormatter(formatter)

        previous_level = logger.level
        previous_propagate = logger.propagate

        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        logger.propagate = False

        try:
            args = self._build_dsync_args(
                logger=logger,
                include_pattern=include_pattern,
                exclude_pattern=exclude_pattern,
            )

            self.module.log(msg=f"args: {args}")

            # dirsync.sync() returns the paths it added, updated or purged.
            touched = dirsync.sync(
                self.source_directory,
                self.destination_directory,
                "sync",
                **args,
            )

            log_contents = tail.contents()
            self.module.log(msg=f"log_contents: {log_contents}")

            changed, failed, msg = self._evaluate_sync_result(touched, log_contents)

        except Exception as exc:
            failed = True
            msg = f"Directory synchronization failed: {exc}"
        finally:
            logger.removeHandler(handler)
            handler.close()
            logger.setLevel(previous_level)
            logger.propagate = previous_propagate

        return {
            "changed": changed,
            "failed": failed,
            "msg": msg,
        }

    def _predict_changes(self) -> bool:
        """
        Check mode: tell whether a real run would copy, update or purge anything.

        Uses dirsync's own comparison (C(Syncer._compare), which only reads) with the same
        include/exclude options, then applies the rules of the real sync: new files and
        directories, source files newer than their target (mtime), and with C(purge)
        files only present in the destination.
        """
        if not os.path.isdir(self.destination_directory):
            return True  # only reached with create=true (validated before)

        include = self._build_filter_pattern(self.include_pattern)
        exclude = self._build_filter_pattern(self.exclude_pattern)
        args = self._build_dsync_args(logger=logging.getLogger("dirsync"),
                                      include_pattern=include, exclude_pattern=exclude)

        syncer = dirsync.syncer.Syncer(self.source_directory, self.destination_directory, "sync", **args)
        dcmp = syncer._compare(self.source_directory, self.destination_directory)

        # _compare() also yields phantom ancestors (e.g. "c.con" for "sub/c.conf");
        # the real sync skips entries that do not exist in the source, so do we.
        if any(os.path.exists(os.path.join(self.source_directory, rel)) for rel in dcmp.left_only):
            return True
        if args.get("purge") and dcmp.right_only:
            return True

        for rel in dcmp.common:
            src = os.path.join(self.source_directory, rel)
            dst = os.path.join(self.destination_directory, rel)
            try:
                st_src, st_dst = os.stat(src), os.stat(dst)
            except OSError:
                continue
            if os.path.isfile(src) and int((st_src.st_mtime - st_dst.st_mtime) * 1000) > 0:
                return True

        return False

    def _validate_directories(self) -> Optional[Dict[str, Any]]:
        """
        Validate the source and destination directory inputs.

        Returns:
            Optional[dict]: Error result dictionary when validation fails,
            otherwise C(None).
        """
        if not os.path.isdir(self.source_directory):
            return {
                "failed": True,
                "changed": False,
                "msg": "The source directory does not exist.",
            }

        create = bool((self.arguments or {}).get("create"))
        if not create and not os.path.isdir(self.destination_directory):
            return {
                "failed": True,
                "changed": False,
                "msg": "The destination directory does not exist.",
            }

        return None

    def _build_filter_pattern(self, patterns: Optional[List[str]]) -> Optional[str]:
        """
        Convert a list of regex fragments into a single dirsync filter regex.

        Args:
            patterns: List of regex fragments.

        Returns:
            Optional[str]: Combined regex string or C(None) when no valid
            patterns were supplied.
        """
        if not patterns:
            return None

        normalized_patterns = [pattern for pattern in patterns if pattern]
        if not normalized_patterns:
            return None

        combined = "|".join(normalized_patterns)
        return f".*(?:{combined}).*"

    def _build_dsync_args(
        self,
        logger: logging.Logger,
        include_pattern: Optional[str],
        exclude_pattern: Optional[str],
    ) -> Dict[str, Any]:
        """
        Build the keyword arguments passed to C(dirsync.sync).

        Args:
            logger: Logger instance used by dirsync.
            include_pattern: Optional include regex.
            exclude_pattern: Optional exclude regex.

        Returns:
            Dict[str, Any]: dirsync keyword argument dictionary.
        """
        if self.arguments and isinstance(self.arguments, dict):
            create = bool(self.arguments.get("create", False))
            verbose = bool(self.arguments.get("verbose", False))
            purge = bool(self.arguments.get("purge", False))
        else:
            create = False
            verbose = False
            purge = False

        args: Dict[str, Any] = {
            "create": create,
            "verbose": verbose,
            "purge": purge,
            "logger": logger,
            # No "force": dirsync then chmods target directories to 1911 (= 0o3567, the
            # comment there says 0o777), the parent of the destination too, and updated
            # files to 1638 (= 0o3146).
        }

        # dirsync expects lists of regexes; a plain string would be split into characters.
        if include_pattern:
            args["include"] = [include_pattern]

        if exclude_pattern:
            args["exclude"] = [exclude_pattern]

        return args

    def _evaluate_sync_result(self, touched, log_contents: str) -> Tuple[bool, bool, str]:
        """
        Derive changed, failed and the status message from a dirsync run.

        Args:
            touched: Paths dirsync added, updated or purged (return value of C(dirsync.sync)).
            log_contents: Captured tail of the dirsync log; its report ends with
                "there were errors in ..." lines when copying, updating or purging failed.

        Returns:
            Tuple[bool, bool, str]: changed flag, failed flag and status message.
        """
        changed = bool(touched)

        errors = [line for line in log_contents.splitlines() if line.startswith("there were errors")]
        if errors:
            return changed, True, "Directory synchronization failed: " + " ".join(errors) + "\n" + log_contents

        if changed:
            return True, False, "The directories were successfully synchronized."
        return False, False, "The directories are already synchronized."


def main() -> None:
    """
    Create the Ansible module instance and execute the synchronization workflow.

    The function defines the module argument specification, instantiates the
    wrapper class, runs the synchronization logic, and returns the final result
    to Ansible.
    """
    args = dict(
        source_directory=dict(required=True, type="path"),
        destination_directory=dict(required=True, type="path"),
        arguments=dict(
            required=False,
            type="dict",
            options=dict(
                create=dict(type="bool", default=False),
                purge=dict(type="bool", default=False),
                verbose=dict(type="bool", default=False),
            ),
        ),
        include_pattern=dict(required=False, type="list", elements="str"),
        exclude_pattern=dict(required=False, type="list", elements="str"),
    )

    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=True,
    )

    if not HAS_DIRSYNC:
        module.fail_json(msg=missing_required_lib("dirsync"), exception=DIRSYNC_IMPORT_ERROR)

    module_wrapper = Sync(module)
    result = module_wrapper.run()

    module.log(msg=f"= result: {result}")
    finish(module, result)


if __name__ == "__main__":
    main()
