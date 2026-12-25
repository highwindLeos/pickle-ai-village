'
' Pickle AI Village - hidden launcher (run with wscript.exe)
'
' 1. Reads HOST / PORT from .env (default 127.0.0.1:8792).
' 2. Starts server.py completely hidden (no cmd / PowerShell / console window).
'    Prefers .venv\Scripts\pythonw.exe (GUI binary, never allocates a console);
'    server.py then appends its output to data\server.log.
'    Without pythonw.exe it falls back to .venv\Scripts\python.exe in window
'    style 0 (hidden) with stdout+stderr redirected to data\server.log.
' 3. Waits up to ~15 seconds for /api/health, then opens the village in a
'    dedicated Edge / Chrome app-mode window (--app=, no address bar or tabs,
'    taskbar icon from the page favicon / --app window icon). Falls back to
'    the default browser when neither Edge nor Chrome is installed.
'
Option Explicit

Dim fso, shell, repoDir, host, port, openHost, url
Dim dataDir, logPath, serverPy, python, pythonw, installBat
Dim envPath, envExample

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

repoDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = repoDir

host = "127.0.0.1"
port = "8792"
envPath = fso.BuildPath(repoDir, ".env")
envExample = fso.BuildPath(repoDir, ".env.example")
ReadEnv envPath

If Len(host) = 0 Then host = "127.0.0.1"
If Len(port) = 0 Then port = "8792"
openHost = host
If openHost = "0.0.0.0" Or openHost = "::" Or openHost = "*" Then openHost = "127.0.0.1"
url = "http://" & openHost & ":" & port

dataDir = fso.BuildPath(repoDir, "data")
If Not fso.FolderExists(dataDir) Then
    On Error Resume Next
    fso.CreateFolder dataDir
    On Error GoTo 0
End If
logPath = fso.BuildPath(dataDir, "server.log")

serverPy = fso.BuildPath(repoDir, "server.py")
If Not fso.FileExists(serverPy) Then
    MsgBox "server.py was not found in:" & vbCrLf & repoDir, vbExclamation, "Pickle AI Village"
    WScript.Quit 1
End If

' ---- already running? just open the app window ----
If Not IsServerUp(url) Then
    python = fso.BuildPath(repoDir, ".venv\Scripts\python.exe")
    pythonw = fso.BuildPath(repoDir, ".venv\Scripts\pythonw.exe")

    ' first run: create the virtualenv (hidden, "< nul" so install.bat's pause returns)
    If Not fso.FileExists(python) Then
        installBat = fso.BuildPath(repoDir, "install.bat")
        If fso.FileExists(installBat) Then
            shell.Run "cmd /c """"" & installBat & """ < nul""", 0, True
        End If
    End If

    ' first run: copy .env.example -> .env
    If Not fso.FileExists(envPath) And fso.FileExists(envExample) Then
        On Error Resume Next
        fso.CopyFile envExample, envPath, False
        On Error GoTo 0
    End If

    If fso.FileExists(pythonw) Then
        ' pythonw.exe is a GUI-subsystem binary: no console window is ever created.
        ' server.py logs its stdout/stderr to data\server.log when there is no console.
        shell.Run """" & pythonw & """ """ & serverPy & """", 0, False
    ElseIf fso.FileExists(python) Then
        ' fallback without pythonw.exe: python.exe hidden (window style 0) through cmd,
        ' with stdout+stderr appended to data\server.log
        shell.Run "cmd /c """"" & python & """ """ & serverPy & """ >> """ & logPath & """ 2>&1""", 0, False
    Else
        MsgBox "Python environment (.venv) was not found." & vbCrLf & _
               "Please run install.bat once, then try again." & vbCrLf & _
               "See data\server.log for details.", vbExclamation, "Pickle AI Village"
        WScript.Quit 1
    End If

    ' wait up to ~15 seconds for /api/health (30 x 500 ms)
    Dim i, up
    up = False
    For i = 1 To 30
        WScript.Sleep 500
        If IsServerUp(url) Then
            up = True
            Exit For
        End If
    Next
    If Not up Then
        MsgBox "Pickle AI Village did not respond at " & url & " within 15 seconds." & vbCrLf & _
               "Check data\server.log for details.", vbExclamation, "Pickle AI Village"
        WScript.Quit 1
    End If
End If

OpenAppWindow url
WScript.Quit 0


' ================================================================ helpers

Sub ReadEnv(envFile)
    If Not fso.FileExists(envFile) Then Exit Sub
    Dim ts, txt, t, idx, key, val
    On Error Resume Next
    Set ts = fso.OpenTextFile(envFile, 1, False)
    If Err.Number <> 0 Then
        Err.Clear
        Exit Sub
    End If
    Do While Not ts.AtEndOfStream
        txt = ts.ReadLine
        t = Trim(txt)
        If Len(t) > 0 And Left(t, 1) <> "#" Then
            If LCase(Left(t, 7)) = "export " Then t = Trim(Mid(t, 8))
            idx = InStr(t, "=")
            If idx > 1 Then
                key = UCase(Trim(Left(t, idx - 1)))
                val = Trim(Mid(t, idx + 1))
                idx = InStr(val, " #")
                If idx > 0 Then val = Trim(Left(val, idx - 1))
                If Len(val) >= 2 Then
                    If (Left(val, 1) = """" And Right(val, 1) = """") Or (Left(val, 1) = "'" And Right(val, 1) = "'") Then
                        val = Mid(val, 2, Len(val) - 2)
                    End If
                End If
                val = Replace(Replace(val, " ", ""), vbTab, "")
                If key = "HOST" Then
                    If Len(val) > 0 Then host = val
                ElseIf key = "PORT" Then
                    If Len(val) > 0 Then port = val
                End If
            End If
        End If
    Loop
    ts.Close
    Err.Clear
    On Error GoTo 0
End Sub

Function IsServerUp(baseUrl)
    Dim http
    IsServerUp = False
    On Error Resume Next
    Set http = CreateObject("MSXML2.XMLHTTP")
    If Err.Number <> 0 Then
        Err.Clear
        Exit Function
    End If
    http.setTimeouts 1000, 1000, 1000, 3000
    Err.Clear
    http.Open "GET", baseUrl & "/api/health", False
    http.Send
    If Err.Number = 0 Then
        If http.Status = 200 Then IsServerUp = True
    End If
    Err.Clear
    On Error GoTo 0
End Function

Function FindInPath(exeName)
    Dim dirs, d, candidate
    FindInPath = ""
    On Error Resume Next
    dirs = Split(shell.ExpandEnvironmentStrings("%PATH%"), ";")
    For Each d In dirs
        d = Trim(Replace(d, """", ""))
        If Len(d) > 0 Then
            candidate = fso.BuildPath(d, exeName)
            If fso.FileExists(candidate) Then
                FindInPath = candidate
                Exit Function
            End If
        End If
    Next
    Err.Clear
    On Error GoTo 0
End Function

Function FindBrowserApp()
    Dim candidates, p
    FindBrowserApp = ""
    candidates = Array( _
        shell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%LocalAppData%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles%\Google\Chrome\Application\chrome.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"), _
        shell.ExpandEnvironmentStrings("%LocalAppData%\Google\Chrome\Application\chrome.exe") _
    )
    For Each p In candidates
        If InStr(p, "%") = 0 Then
            If fso.FileExists(p) Then
                FindBrowserApp = p
                Exit Function
            End If
        End If
    Next
    p = FindInPath("msedge.exe")
    If Len(p) > 0 Then
        FindBrowserApp = p
        Exit Function
    End If
    p = FindInPath("chrome.exe")
    If Len(p) > 0 Then FindBrowserApp = p
End Function

Sub OpenAppWindow(appUrl)
    Dim browser
    browser = FindBrowserApp()
    If Len(browser) > 0 Then
        ' Edge / Chrome app mode: dedicated window with no address bar or tabs.
        ' The title bar / taskbar icon comes from the page's favicon (.ico).
        shell.Run """" & browser & """ --app=" & appUrl, 1, False
    Else
        ' no Edge / Chrome found: fall back to the default browser
        shell.Run appUrl, 1, False
    End If
End Sub
