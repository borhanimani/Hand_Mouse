# Signing the .exe (optional, Authenticode)

**The .exe built by `build_windows.bat` is NOT signed.** Windows SmartScreen and antivirus may warn
about it. Never claim an unsigned file is signed, and never use a fake or self-made certificate to
look trusted.

## Get a real certificate

Buy a code-signing certificate from a recognised certificate authority (OV or EV), or use Microsoft's
managed signing service if you qualify. Identity checks take days. The private key must stay secret
and out of the repository.

## Sign (Windows SDK `signtool`)

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a release\HandMouse.exe
```
(Use your certificate authority's timestamp address. Signing needs internet on the *signing
machine* only; the program itself never does.)

## Verify

```powershell
signtool verify /pa /v release\HandMouse.exe
Get-AuthenticodeSignature release\HandMouse.exe | Format-List
```
Status must be `Valid` and the signer must be you. After signing, publish the SHA-256 of the signed
file (`certutil -hashfile release\HandMouse.exe SHA256`).
