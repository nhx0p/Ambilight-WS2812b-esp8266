' Lance l'Ambilight en arriere-plan, sans aucune fenetre.
' Une icone apparait dans la zone de notification, a cote de l'horloge.
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
python  = dossier & "\.venv\Scripts\pythonw.exe"

If fso.FileExists(python) Then
    sh.CurrentDirectory = dossier
    sh.Run """" & python & """ """ & dossier & "\main.py""", 0, False
Else
    ' Pas encore d'environnement Python : run.bat s'occupe de tout installer.
    sh.Run """" & dossier & "\run.bat""", 1, False
End If
