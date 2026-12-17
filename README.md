# Postwoman

A lightweight REST API client for Ubuntu. No login, everything stays on this machine.

## Use

```bash
./install.sh            # add it to the app menu (once), then open "Postwoman"
python3 -m postwoman    # or run it directly from this folder
./uninstall.sh          # remove it from the app menu (keeps your data)
```

The app runs from this folder. If you move the folder, run `./install.sh` again.

- **Send:** pick a method, enter a URL, press Send or `Ctrl+Enter`.
- **Save:** press Save or `Ctrl+S` and choose a collection. `Save as` makes a copy.
- **curl:** paste a curl command into the URL bar and the request fills itself in.

## Your data

Collections and saved API calls live in `~/.local/share/postwoman/postwoman.db`.
To back them up, close the app and copy that file. Saved tokens and passwords are
stored in it unencrypted (the file is readable only by your user).

## Requirements

Python 3, `python3-gi` and `gir1.2-webkit2-4.1` (already present on Ubuntu 26.04 here).

## Tests

```bash
python3 -m unittest discover
```
# postwoman
