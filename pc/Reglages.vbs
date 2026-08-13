' Lance l'Ambilight (s'il ne tourne pas deja) et ouvre l'interface
' dans le navigateur.
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
python  = dossier & "\.venv\Scripts\pythonw.exe"

If fso.FileExists(python) Then
    sh.CurrentDirectory = dossier
    sh.Run """" & python & """ """ & dossier & "\main.py"" --settings", 0, False
Else
    sh.Run """" & dossier & "\run.bat"" --settings", 1, False
End If
