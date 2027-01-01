$ErrorActionPreference = 'Stop'
$proje = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $proje 'GlowDeck.exe'
$vbs = Join-Path $proje 'start-hidden.vbs'
$gorev = 'GlowDeckAmbiyans'

# settings.json icindeki autostart_mode (yoksa window)
$mod = 'window'
$ayarYolu = Join-Path $proje 'settings.json'
if (Test-Path $ayarYolu) {
    try {
        $j = Get-Content $ayarYolu -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($j.autostart_mode) { $mod = [string]$j.autostart_mode }
        elseif ($j.otomatik_baslat_mod) { $mod = [string]$j.otomatik_baslat_mod }
        $eski = @{ pencere = 'window'; oyun = 'game'; film = 'movie'; muzik = 'music'; ortalama = 'average'; baskin = 'dominant'; kenar = 'edge' }
        if ($eski.ContainsKey($mod)) { $mod = $eski[$mod] }
    } catch {}
}

if (Test-Path $exe) {
    # Paketlenmis exe (konsol penceresi yok): kendini --ambiyans modunda calistirir
    $program = $exe
    $arguman = "--ambiyans --mod $mod"
} else {
    # Eski yontem: wscript + start-hidden.vbs (python.exe konsol penceresi acilmadan)
    $program = 'wscript.exe'
    $arguman = "`"$vbs`" --mod $mod"
}
$eylem = New-ScheduledTaskAction -Execute $program -Argument $arguman -WorkingDirectory $proje
$tetik = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERNAME"
$tetik.Delay = 'PT20S'
$ayarlar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Hidden
$asil = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $gorev -Action $eylem -Trigger $tetik -Settings $ayarlar `
    -Principal $asil -Description 'GlowDeck ekran ambiyansi (oturum acilinca arka planda baslar)' -Force | Out-Null

# Kontrol uygulamasi tepside otomatik baslasin (kasa, klavye, fare isiklari da yansin;
# arka plan ambiyansi varsa seridi o surmeye devam eder, uygulama renkleri izler)
$gorevTepsi = 'GlowDeckTepsi'
if (Test-Path $exe) {
    $eylemT = New-ScheduledTaskAction -Execute $exe -Argument '--gizli' -WorkingDirectory $proje
    $tetikT = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERNAME"
    $tetikT.Delay = 'PT35S'
    $ayarlarT = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Hidden
    Register-ScheduledTask -TaskName $gorevTepsi -Action $eylemT -Trigger $tetikT -Settings $ayarlarT `
        -Principal $asil -Description 'GlowDeck kontrol uygulamasi (tepsi; kasa/klavye/fare isiklari)' -Force | Out-Null
} else {
    Write-Host "UYARI: $exe yok; '$gorevTepsi' gorevi kurulmadi (yalnizca ambiyans gorevi kuruldu)."
}

Write-Host "Otomatik baslatma kuruldu: '$gorev' (oturum acilinca +20 sn, mod=$mod, arka plan) + '$gorevTepsi' (tepsi, +35 sn)."
Write-Host "Kaldirmak icin: autostart-remove.bat"
