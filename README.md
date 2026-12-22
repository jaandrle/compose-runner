[Gitea](https://gitea.jaandrle.cz/jaandrle/compose-runner) | [GitHub mirror](https://github.com/jaandrle/compose-runner)

# compose-runner

Search your XCompose mappings from KRunner or a terminal.

## Requirements

- Python 3.9+
- For KRunner: Plasma 6 with Klipper, plus D-Bus and GObject bindings for `/usr/bin/python3`

| Distribution | Command |
| --- | --- |
| Debian/Ubuntu | `sudo apt install python3-dbus python3-gi` |
| Fedora | `sudo dnf install python3-dbus python3-gobject` |
| Arch | `sudo pacman -S python-dbus python-gobject` |
| openSUSE | `sudo zypper install python3-dbus-python python3-gobject` |

`--install` checks the bindings and installs nothing if they are missing.
Terminal use (`--search`, `--list`) needs only Python.

## Install

One command downloads and installs the script:

```bash
curl -fsSL https://gitea.jaandrle.cz/jaandrle/compose-runner/raw/branch/main/compose-runner.py -o compose-runner.py \
  && python3 compose-runner.py --install
kquitapp6 krunner
```

`--install` copies the script to `~/.local/bin/compose-runner`.
The directory `~/.local/bin` must be in your PATH.
You can delete the downloaded file after the install.

If `~/.local/bin/compose-runner` exists and is not a copy of this script, `--install` stops.
Use `--update` to replace the file, or `--name NAME` to install as another command.

Use `--name NAME` with `--install` to install a command with a different name.
Only one install is active: each install replaces the KRunner service files.

From a clone, use `./compose-runner.py --install` instead.

Open KRunner (Alt+Space) and type `compose`, followed by a search term such as `compose arrow`.
You can search by character, name, comment, key sequence or Unicode code.
Select a result to copy the character. Extra actions copy the key sequence or Unicode code.

## Terminal use

```bash
compose-runner --search arrow   # after --install
./compose-runner.py --search arrow   # search
./compose-runner.py --list           # export all mappings (e.g. for Television)
./compose-runner.py --file ~/.XCompose --search arrow
```

## Which Compose file is read

The first of these: `--file`, `$XCOMPOSEFILE`, `$XDG_CONFIG_HOME/XCompose`, `~/.XCompose`,
or the system file for your locale. `include` lines are followed.

## Uninstall

The installed copy removes itself, so this also works after you delete the download.
For a command installed with `--name`, run that command with `--uninstall` instead:

```bash
compose-runner --uninstall
kquitapp6 krunner
pkill -f "$HOME/.local/bin/compose-runner"   # stop a running runner
```

The uninstall also removes the files of an older install below `~/.local/share`.
