' Avvio immediato senza finestra console di PaoloSoft Client (Splash Screen < 0.3s)
' Supporta la cartella portabile PaoloSoft_client (con config.json locale).

Option Explicit

Dim shell, fso, scriptRoot, appDir, pythonW, mainPy, cmd

Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptRoot = fso.GetParentFolderName(WScript.ScriptFullName)
appDir = scriptRoot
If Not fso.FileExists(appDir & "\main.py") Then
    appDir = fso.GetParentFolderName(fso.GetParentFolderName(scriptRoot))
End If

pythonW = appDir & "\venv\Scripts\pythonw.exe"
mainPy = appDir & "\main.py"

If Not fso.FileExists(pythonW) Then
    MsgBox "Ambiente Python PaoloSoft Client non trovato in:" & vbCrLf & pythonW & vbCrLf & "Avvia prima Avvia-Client.bat.", vbCritical, "PaoloSoft Client"
    WScript.Quit 1
End If

If Not fso.FileExists(mainPy) Then
    MsgBox "Sorgente main.py non trovato in:" & vbCrLf & mainPy, vbCritical, "PaoloSoft Client"
    WScript.Quit 1
End If

Dim envProc
Set envProc = shell.Environment("Process")
envProc("PAOLOSOFT_FORCE_HTTP_CLIENT") = "1"

shell.CurrentDirectory = appDir
cmd = """" & pythonW & """ """ & mainPy & """"
shell.Run cmd, 1, False
