$ErrorActionPreference = 'Continue'
foreach ($gorev in @('GlowDeckAmbiyans', 'GlowDeckTepsi')) {
    try {
        Unregister-ScheduledTask -TaskName $gorev -Confirm:$false
        Write-Host "Otomatik baslatma kaldirildi ('$gorev')."
    } catch {
        Write-Host "Gorev bulunamadi ya da zaten kaldirilmis: $gorev"
    }
}
