' GlowDeck ambiyansini gizli pencerede baslatir (siyah konsol acilmaz).
' Kullanim: wscript start-hidden.vbs [ambience.py'ye gecirilecek argumanlar...]
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
proje = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = proje
ek = ""
For i = 0 To WScript.Arguments.Count - 1
    ek = ek & " """ & WScript.Arguments(i) & """"
Next
python = proje & "\.venv\Scripts\python.exe"
komut = """" & python & """ -W ignore """ & proje & "\ambience.py""" & ek
sh.Run komut, 0, False
