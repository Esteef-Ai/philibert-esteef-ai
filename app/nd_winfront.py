r"""Windows that Philibert opens for the person - an Open/folder dialog, an Explorer
window - in FRONT of Philibert's own window, not behind it.

Why they opened behind: the server is a background process, and Windows only lets
the process the person is using (Philibert's window) put a window in front. The old
dialogs were given an owner form marked TopMost, but that form was never shown,
so TopMost did nothing. Here the owner is shown (invisible, 1x1, centred), made
topmost, and brought forward by joining the foreground window's input queue for a
moment (AttachThreadInput) - the documented way for a helper to take the front.

    run_dialog(ps_body, env)       ps_body uses $o as the dialog owner: $d.ShowDialog($o)
    open_folder(folder, select)    Explorer (Finder on a Mac) on the folder, in front
"""
import base64
import os
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# [NdFront.U]::Front(hwnd): restore it if minimised, then put it in front with keyboard focus.
FRONT_PS = (
    "Add-Type -Namespace NdFront -Name U -MemberDefinition '"
    "[DllImport(\"user32.dll\")] public static extern IntPtr GetForegroundWindow();"
    "[DllImport(\"user32.dll\")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);"
    "[DllImport(\"kernel32.dll\")] public static extern uint GetCurrentThreadId();"
    "[DllImport(\"user32.dll\")] public static extern bool AttachThreadInput(uint a, uint b, bool on);"
    "[DllImport(\"user32.dll\")] public static extern bool SetForegroundWindow(IntPtr h);"
    "[DllImport(\"user32.dll\")] public static extern bool BringWindowToTop(IntPtr h);"
    "[DllImport(\"user32.dll\")] public static extern bool IsIconic(IntPtr h);"
    "[DllImport(\"user32.dll\")] public static extern bool ShowWindow(IntPtr h, int c);"
    "public static bool Front(IntPtr h) {"
    " if (IsIconic(h)) ShowWindow(h, 9);"
    " uint me = GetCurrentThreadId(); uint fg = GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero);"
    " bool joined = fg != 0 && fg != me && AttachThreadInput(me, fg, true);"
    " BringWindowToTop(h); bool ok = SetForegroundWindow(h);"
    " if (joined) AttachThreadInput(me, fg, false);"
    " return ok; }';"
)

# $o: the dialog's owner - shown, invisible, topmost and in front, so the dialog it owns opens on top.
OWNER_PS = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Add-Type -AssemblyName System.Windows.Forms;"
    + FRONT_PS +
    "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false;"
    "FormBorderStyle='None';StartPosition='CenterScreen';Opacity=0;"
    "Size=(New-Object System.Drawing.Size 1,1)};"
    "$o.Show();[void][NdFront.U]::Front($o.Handle);$o.Activate();"
)


def _ps(script, timeout, env=None):
    """Run a PowerShell script (sent encoded, so no quoting can break it) -> CompletedProcess."""
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    return subprocess.run(["powershell", "-NoProfile", "-STA", "-EncodedCommand", enc], capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout, env={**os.environ, **(env or {})},
                          creationflags=NO_WINDOW)


def run_dialog(ps_body, env=None, timeout=600):
    """A Windows Forms dialog in front of everything. ps_body shows it with $d.ShowDialog($o)
    and writes the answer with [Console]::Out.Write. -> the answer, or "" (cancelled / failed)."""
    try:
        r = _ps(OWNER_PS + ps_body + ";$o.Close()", timeout, env)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (r.stdout or "").strip()


# Find the Explorer window showing the folder (one already open counts - no second copy) and bring it forward.
_EXPLORER_FRONT_PS = (
    FRONT_PS +
    "$want=[IO.Path]::GetFullPath($env:ND_FOLDER).TrimEnd('\\');$sh=New-Object -ComObject Shell.Application;"
    "for($i=0;$i -lt 40;$i++){"
    " foreach($w in @($sh.Windows())){"
    "  try{$p=$w.Document.Folder.Self.Path}catch{continue};"
    "  if($p -and $p.TrimEnd('\\') -ieq $want){"
    "   if($env:ND_SELECT){try{$w.Document.SelectItem($w.Document.Folder.ParseName($env:ND_SELECT),29)}catch{}};"
    "   [void][NdFront.U]::Front([IntPtr]$w.HWND);[Console]::Out.Write('front');exit}};"
    " if($i -eq 0){if($env:ND_SELECT){Start-Process explorer.exe ('/select,\"'+(Join-Path $want $env:ND_SELECT)+'\"')}"
    "  else{Start-Process explorer.exe ('\"'+$want+'\"')}};"
    " Start-Sleep -Milliseconds 250};[Console]::Out.Write('opened')"
)


def open_folder(folder, select=None):
    """Show the folder in Explorer (Finder on a Mac), in front of Philibert; select: a file in it
    to highlight. -> True when it opened."""
    folder = Path(folder)
    if not folder.is_dir():
        return False
    name = Path(select).name if select else ""
    if name and not (folder / name).exists():
        name = ""
    try:
        if sys.platform == "win32":
            r = _ps(_EXPLORER_FRONT_PS, 30, {"ND_FOLDER": str(folder), "ND_SELECT": name})
            return r.returncode == 0
        if sys.platform == "darwin":
            args = ["open", "-R", str(folder / name)] if name else ["open", str(folder)]
            return subprocess.run(args, timeout=20).returncode == 0
        return subprocess.run(["xdg-open", str(folder)], timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
