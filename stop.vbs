' GlowDeck ambiyansi gizlice durdurur (pencere acmaz).
Set sh = CreateObject("WScript.Shell")
proje = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.Run "cmd.exe /c """"" & proje & "\stop.bat"" sessiz""", 0, True
