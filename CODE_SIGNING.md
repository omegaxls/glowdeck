# Code signing policy

**Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).**

This policy applies to official Windows releases of **GlowDeck** from the
public repository [`omegaxls/mrstar-led`](https://github.com/omegaxls/mrstar-led).
The project is applying for free code signing through the SignPath Foundation
open-source programme. Until onboarding is complete and the production
certificate is active, releases are unsigned and Windows SmartScreen may show
an "Unknown publisher" warning.

## What is signed

Only artifacts built from this public repository by the official GitHub Actions
workflow (`.github/workflows/release.yml`, Windows runner, from the tagged
release commit) are submitted for signing:

- `GlowDeck.exe` (the application)
- `GlowDeckSetup-<version>.exe` (the Inno Setup installer built from that exe)

Nothing else is signed with this certificate. Local builds, test builds and
third-party components (for example OpenRGB, which users install separately)
are not signed by the project. Build inputs are packed into one ZIP artifact;
the SignPath artifact configuration is in
`.github/signpath/artifact-configuration.xml`.

## Release and approval process

1. A maintainer pushes a version tag (`vX.Y.Z`) that matches `SURUM` in
   `updater.py`.
2. GitHub Actions builds `GlowDeck.exe` and the installer on a
   GitHub-hosted Windows runner, then uploads the unsigned ZIP artifact.
3. The workflow submits one signing request to SignPath. **Every production
   signing request requires manual approval** in the SignPath UI by the
   designated approver.
4. After signing, the workflow checks each file with
   `Get-AuthenticodeSignature` (status `Valid`, signer `SignPath Foundation`),
   writes `SHA256SUMS.txt`, and only then publishes the signed files on the
   GitHub Release.

An artifact is never published if signing fails, its origin is unclear, or its
signature does not verify. Signed files are not modified after signing.

## Team roles

The project is maintained by a single developer, so one person holds the roles
below. All accounts use multi-factor authentication on GitHub and SignPath.

| Role | Member |
|---|---|
| Author / Committer | [@omegaxls](https://github.com/omegaxls) |
| Reviewer | [@omegaxls](https://github.com/omegaxls) |
| Approver (manual signing approval and release) | [@omegaxls](https://github.com/omegaxls) |

Contributions are reviewed by the maintainer before merging to `main`. Anyone
with repository or signing access must use MFA and keep credentials private.
No API tokens or signing secrets are stored in the repository.

## Verifying a download

On Windows, in PowerShell:

```powershell
Get-AuthenticodeSignature .\GlowDeck.exe | Format-List Status, StatusMessage, SignerCertificate
Get-AuthenticodeSignature .\GlowDeckSetup-1.2.0.exe | Format-List Status, StatusMessage, SignerCertificate
Get-FileHash .\GlowDeckSetup-1.2.0.exe -Algorithm SHA256
```

Continue only if `Status` is `Valid`, the signer certificate names
**SignPath Foundation**, and the SHA-256 matches `SHA256SUMS.txt` from the same
GitHub Release. Signing proves who published the file and that it has not been
changed; it does not replace antivirus or safe-download habits.

## What the application does

GlowDeck is a local desktop utility for controlling LED lights:

- It talks to the MR Star BLE strip over Bluetooth Low Energy, to OpenRGB on
  `127.0.0.1` (local TCP port 6742; OpenRGB is not bundled), and to supported
  keyboard/mouse HID devices.
- It may start `OpenRGB.exe` if the user configured its path in
  `settings.json`, and can register a per-user scheduled task (`GlowDeckAmbiyans`)
  for the ambience feature.
- Network access: only GitHub's public Releases API is contacted to check for
  updates (can be disabled in Settings). There is no telemetry, analytics or
  user-account system. Local settings and logs stay next to the executable and
  are never uploaded by the application.
- SignPath receives only the build artifact ZIP (the source-built executables
  listed above) for signing, never user data. See the
  [SignPath privacy policy](https://signpath.io/privacy-policy).

## Reporting a problem

If you find a file carrying this project's signature that does not come from
this repository, or a security issue in the project, please open a private
security advisory at
<https://github.com/omegaxls/mrstar-led/security/advisories/new> (or a GitHub
issue if advisories are unavailable) and report misuse to the SignPath
Foundation at <support@signpath.io>.
