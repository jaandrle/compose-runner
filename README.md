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

```bash
./compose-runner.py --install
kquitapp6 krunner
```

Open KRunner (Alt+Space) and type `compose`, followed by a search term such as `compose arrow`.
You can search by character, name, comment, key sequence or Unicode code.
Selecting a result copies the character. Extra actions copy the key sequence or Unicode code.

## Terminal use

```bash
./compose-runner.py --search arrow   # search
./compose-runner.py --list           # export all mappings (e.g. for Television)
./compose-runner.py --file ~/.XCompose --search arrow
```

## Which Compose file is read

The first of these: `--file`, `$XCOMPOSEFILE`, `$XDG_CONFIG_HOME/XCompose`, `~/.XCompose`,
or the system file for your locale. `include` lines are followed.

## Uninstall

```bash
./compose-runner.py --uninstall
kquitapp6 krunner
pkill -f compose-runner/compose-runner.py   # stop a running runner
```

## License

MIT
