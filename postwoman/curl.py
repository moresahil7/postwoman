"""Turn a pasted curl command into a request dict. Parses text only; nothing is executed."""
import json
import re
from urllib.parse import parse_qsl


class CurlError(ValueError):
    pass


ANSI_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
                "e": "\x1b", "\\": "\\", "'": "'", '"': '"', "?": "?"}
ANSI_CODE = re.compile(r"x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})|([0-7]{1,3})")


def tokenize(s):
    """POSIX shell word splitting, plus bash's $'...' which Chrome emits."""
    out, word, i = [], None, 0
    while i < len(s):
        c = s[i]
        if c in " \t\r\n":
            if word is not None:
                out.append(word)
                word = None
            i += 1
        elif c == "\\":
            if s.startswith("\\\r\n", i):
                i += 3
            elif s.startswith("\\\n", i):
                i += 2
            else:
                word = (word or "") + s[i + 1:i + 2]
                i += 2
        elif c == "'":
            end = s.find("'", i + 1)
            if end < 0:
                raise CurlError("A ' quote is never closed")
            word = (word or "") + s[i + 1:end]
            i = end + 1
        elif c == '"':
            word = word or ""
            i += 1
            while i < len(s) and s[i] != '"':
                if s[i] == "\\" and s[i + 1:i + 2] in ('"', "\\", "$", "`", "\n"):
                    word += s[i + 1].replace("\n", "")
                    i += 2
                else:
                    word += s[i]
                    i += 1
            if i >= len(s):
                raise CurlError('A " quote is never closed')
            i += 1
        elif s.startswith("$'", i):
            word = word or ""
            i += 2
            while i < len(s) and s[i] != "'":
                if s[i] != "\\":
                    word += s[i]
                    i += 1
                elif m := ANSI_CODE.match(s, i + 1):
                    hx, u, big, octal = m.groups()
                    code = int(octal, 8) if octal else int(hx or u or big, 16)
                    if code > 0x10FFFF:
                        raise CurlError(f"Invalid escape \\{m.group()}")
                    word += chr(code)
                    i = m.end()
                else:
                    nxt = s[i + 1:i + 2]
                    word += ANSI_ESCAPES.get(nxt, "\\" + nxt)
                    i += 2
            if i >= len(s):
                raise CurlError("A $' quote is never closed")
            i += 1
            # JS-style surrogate pairs (\ud83d\ude00) become one character.
            word = word.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
        else:
            word = (word or "") + c
            i += 1
    if word is not None:
        out.append(word)
    return out


ALIASES = {
    "-X": "--request", "-H": "--header", "-d": "--data", "-u": "--user", "-b": "--cookie",
    "-G": "--get", "-L": "--location", "-k": "--insecure", "-I": "--head",
    "-s": "--silent", "-S": "--show-error", "-v": "--verbose", "-i": "--include",
    "-F": "--form", "-T": "--upload-file",
}
DATA = {"--data", "--data-raw", "--data-binary", "--data-ascii", "--json"}
TAKES_VALUE = DATA | {"--request", "--header", "--user", "--cookie", "--url"}
SWITCHES = {"--get", "--location", "--insecure", "--head",
            "--silent", "--show-error", "--verbose", "--include", "--compressed"}


def _options(args):
    """Yield (long_flag, value) pairs; a bare URL is yielded as --url."""
    i = 0

    def value_for(flag):
        nonlocal i
        if i >= len(args):
            raise CurlError(f"{flag} needs a value after it")
        i += 1
        return args[i - 1]

    def check(flag, shown):
        if flag in ("--form", "--upload-file"):
            raise CurlError(f"{shown}: file uploads and multipart forms are not supported yet")
        if flag not in TAKES_VALUE | SWITCHES:
            raise CurlError(f"The curl option {shown} is not supported")

    while i < len(args):
        arg = args[i]
        i += 1
        if arg.startswith("--"):
            flag, eq, inline = arg.partition("=")
            check(flag, flag)
            if flag in TAKES_VALUE:
                yield flag, inline if eq else value_for(flag)
            else:
                yield flag, None
        elif arg.startswith("-") and len(arg) > 1:
            j = 1
            while j < len(arg):
                short = "-" + arg[j]
                flag = ALIASES.get(short, short)
                check(flag, short)
                j += 1
                if flag in TAKES_VALUE:
                    yield flag, arg[j:] if j < len(arg) else value_for(short)
                    break
                yield flag, None
        else:
            yield "--url", arg


def _row(key, value):
    return {"key": key, "value": value, "enabled": True}


def parse_curl(command: str) -> dict:
    words = tokenize(command.strip())
    if not words or words[0] != "curl":
        raise CurlError("That doesn't start with curl")

    url, method, data, headers, auth = None, None, [], [], {"type": "none"}
    get = head = follow = is_json = False
    verify = True
    for flag, value in _options(words[1:]):
        if flag == "--url":
            if url is not None:
                raise CurlError(f"Found more than one URL: {url} and {value}")
            url = value
        elif flag == "--request":
            method = value.upper()
        elif flag == "--header":
            key, _, val = value.partition(":")
            headers.append(_row(key.strip().removesuffix(";"), val.strip()))
        elif flag in DATA:
            if value.startswith("@") and flag != "--data-raw":
                raise CurlError(f"{flag} {value}: reading the body from a file is not supported")
            data.append(value)
            is_json |= flag == "--json"
        elif flag == "--user":
            user, _, password = value.partition(":")
            auth = {"type": "basic", "username": user, "password": password}
        elif flag == "--cookie":
            if "=" not in value:
                raise CurlError(f"--cookie {value}: cookie files are not supported")
            headers.append(_row("Cookie", value))
        elif flag == "--get":
            get = True
        elif flag == "--head":
            head = True
        elif flag == "--location":
            follow = True
        elif flag == "--insecure":
            verify = False

    if not url:
        raise CurlError("No URL found in that curl command")

    if is_json:
        present = {h["key"].lower() for h in headers}
        for key in ("Content-Type", "Accept"):
            if key.lower() not in present:
                headers.append(_row(key, "application/json"))

    kept = []
    for h in headers:
        if h["key"].lower() == "authorization" and h["value"].lower().startswith("bearer "):
            auth = {"type": "bearer", "token": h["value"][7:].strip()}
        else:
            kept.append(h)

    body = {"type": "none"}
    if data:
        raw = ("" if is_json else "&").join(data)
        if get:
            url += ("&" if "?" in url else "?") + raw
        else:
            body = _body(raw, kept)

    if not method:
        method = "HEAD" if head else "POST" if body["type"] != "none" else "GET"

    return {"method": method, "url": url, "params": [], "headers": kept, "auth": auth,
            "body": body, "follow_redirects": follow, "verify_tls": verify}


def _body(raw, headers):
    content_type = next((h["value"].lower() for h in headers if h["key"].lower() == "content-type"), "")
    try:
        if isinstance(json.loads(raw), (dict, list)):
            return {"type": "json", "text": raw}
    except ValueError:
        pass
    if content_type in ("", "application/x-www-form-urlencoded") and \
            re.fullmatch(r"[^=&\s]+=[^&]*(&[^=&\s]+=[^&]*)*", raw):
        return {"type": "form", "fields": [_row(k, v) for k, v in parse_qsl(raw, keep_blank_values=True)]}
    return {"type": "text", "text": raw}
