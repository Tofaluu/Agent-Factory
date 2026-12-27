"""Windows notifications, also when no page is open. Off until the reader turns them on."""

import base64
import logging
import os
import subprocess
import sys

from . import config

FLAG = config.DATA / "notifications-on"
ID = "AgentFactory.Dashboard"
WORTH = {
    "owner": "%s is waiting for you",
    "loop": "%s keeps being sent back",
    "unmerged": "%s is approved but not merged",
    "slow": "%s is taking unusually long",
    "limit": "%s is close to its usage limit",
}
TOOLS = {"codex": "Codex", "claude": "Claude"}
SHOW = r"""
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$key = 'HKCU:\Software\Classes\AppUserModelId\' + $env:TOAST_ID
if (-not (Test-Path $key)) { New-Item $key -Force | Out-Null }
Set-ItemProperty $key DisplayName 'Agent factory'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime]
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast activationType="protocol"><visual><binding template="ToastGeneric"><text/><text/></binding></visual></toast>')
$xml.DocumentElement.SetAttribute('launch', $env:TOAST_LINK)
$lines = $xml.GetElementsByTagName('text')
[void]$lines.Item(0).AppendChild($xml.CreateTextNode($env:TOAST_TITLE))
[void]$lines.Item(1).AppendChild($xml.CreateTextNode($env:TOAST_TEXT))
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:TOAST_ID).Show((New-Object Windows.UI.Notifications.ToastNotification $xml))
"""


def possible():
    return sys.platform == "win32" and not config.DEMO


def wanted():
    return possible() and FLAG.exists()


def show(title, text, route="/"):
    """Texts go in as environment variables, never as part of the script."""
    done = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-EncodedCommand",
            base64.b64encode(SHOW.encode("utf-16-le")).decode(),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env=os.environ
        | {
            "TOAST_ID": ID,
            "TOAST_TITLE": title,
            "TOAST_TEXT": text,
            "TOAST_LINK": "http://127.0.0.1:%d/#%s" % (config.WEB_PORT, route),
        },
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode:
        raise OSError("Windows did not show the notification: " + done.stderr.strip()[-300:])


def picture(alerts, turns):
    return {
        "alerts": {a["key"]: a for a in alerts if a["kind"] in WORTH},
        "turns": {t["id"]: t for t in turns},
    }


def news(old, new):
    """What happened between two pictures: (title, text, page). Nothing at the first one."""
    if old is None:
        return []
    out = [
        (
            "{} finished its turn{}".format(
                TOOLS[t["tool"]], " in " + t["folder"] if t.get("folder") else ""
            ),
            "It waits for your next message.",
            "/",
        )
        for key, t in new["turns"].items()
        if t["state"] == "yours" and old["turns"].get(key, t)["state"] != "yours"
    ]
    for key, a in new["alerts"].items():
        if key not in old["alerts"] or a["kind"] == "limit" and a["level"] > old["alerts"][key]["level"]:
            about = TOOLS[a["title"]] if a["kind"] == "limit" else a["about"]
            out.append(
                (
                    WORTH[a["kind"]] % about,
                    "%d%% is used." % a["amount"] if a["kind"] == "limit" else a["title"] or "",
                    "/" if a["kind"] == "limit" else "/t/" + a["about"],
                )
            )
    return out


def tell(happened):
    """One notification for all of it."""
    if not happened:
        return
    title, text, route = (
        happened[0]
        if len(happened) == 1
        else ("%d things need a look" % len(happened), ". ".join(h[0] for h in happened[:4]), "/")
    )
    try:
        show(title, text, route)
    except (OSError, subprocess.SubprocessError):
        logging.getLogger("factory").exception("no notification")
