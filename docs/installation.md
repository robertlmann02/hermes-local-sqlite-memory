# Installation

## Choose the runtime and target

Mann Memory requires Python 3.11+ and SQLite with FTS5. Linux is the reference
environment. Hardened file handling and installer locking use POSIX facilities;
do not assume Windows or macOS parity. Native integration also
requires Hermes Agent's memory-provider plugin API. Use the Python environment
that will actually run the provider; a different shell interpreter may have a
different SQLite build.

Check FTS5 without opening a live database:

```bash
python -c 'import sqlite3; c = sqlite3.connect(":memory:"); c.execute("CREATE VIRTUAL TABLE probe USING fts5(text)"); print("FTS5 available")'
```

## Python package

Install from a reviewed local checkout into your chosen owner-managed virtual
environment. Do not inject a package into Hermes' selected PM-managed environment
with pip. For those installations, use the directory-provider workflow below and
the runtime's supported plugin admission/setup process. See the authoritative
[Hermes provider installation guide](https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin#installation-layouts)
for runtime-specific preparation and dependency admission.

For a standalone, owner-managed environment:

```bash
python -m pip install .
mann-memory --help
```

This installs the `hermes-mann-memory` distribution and standalone operator CLI.
It does not itself select the provider in a Hermes profile. No package-index
publication is required for a local source installation.

## Hermes plugin

Use the complete-package installer with an explicit target home. Preview first;
`--apply` performs the installation:

```bash
python scripts/install_plugin.py --home /path/to/hermes-home
python scripts/install_plugin.py --home /path/to/hermes-home --apply
```

After package installation, the module entry point accepts the same options:

```bash
python -m mann_memory.install --home /path/to/hermes-home --apply
```

The installer defaults to dry-run, preserves a backup when replacing an existing
plugin, and promotes the complete staged package atomically. It does not change
provider configuration or restart Hermes.

The target plugin directory is `<Hermes home>/plugins/mann_memory/`; it must contain
the complete Python package and `plugin.yaml`, not just two Python files. Named
profiles use their own Hermes homes. Do not install into every profile by default.

After installation, select the same Hermes home/profile in your Hermes runtime
before running configuration commands. The installer's `--home` option does not
select the target for later `hermes` commands. With that target selected, run:

```bash
hermes config set memory.provider mann_memory
hermes memory status
```

Restart only the affected Hermes CLI or gateway process. Check the provider name
and run a synthetic store/search round trip. Native `hermes mann_memory` commands
depend on the installed Hermes CLI extension support; the standalone
`mann-memory` command is an alternative operator surface.

## Upgrade and rollback

Back up the database and configuration before upgrading. Stop affected writers
while replacing plugin code. Keep the previous complete package for code rollback;
code rollback does not undo database changes. Test database recovery separately
using [backup and recovery](backup-and-recovery.md). Do not downgrade schema metadata by hand.

See [configuration](configuration.md) for defaults and [troubleshooting](troubleshooting.md)
for loader, interpreter, and FTS5 failures.
