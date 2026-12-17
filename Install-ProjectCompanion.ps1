# Project Companion installer (Windows 10/11, PowerShell 5.1+).
# Nothing is downloaded until you say yes to that specific item.
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoZipUrl = 'https://github.com/xentrav/Project-Companion/archive/refs/heads/main.zip'
$PythonUrl  = 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip'
# get-pip.py comes from a pinned commit of the official pypa/get-pip repository and must match this SHA-256.
$GetPipUrl    = 'https://raw.githubusercontent.com/pypa/get-pip/3897b07008457fda1295d51757966f9190d612b1/public/get-pip.py'
$GetPipSha256 = '5e94c07a6edd97b0253953e677990add4f01a9ae5a56ee3ff00fbfa17156985f'
$ModelUrl   = 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'
$ModelName  = 'vosk-model-small-en-us-0.15'
$BigModelUrl  = 'https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip'
$BigModelName = 'vosk-model-en-us-0.22-lgraph'
$script:LogFile = $null
$StartMenu  = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Project Companion.lnk'
$Desktop    = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Project Companion.lnk'
$script:reAdd = $false   # true while we have temporarily removed the firewall block
$RuleNames  = @('Project Companion block outbound (python.exe)', 'Project Companion block outbound (pythonw.exe)')

function Say($text, $color = 'White') { Write-Host $text -ForegroundColor $color }
function Step($text) { Write-Host ''; Write-Host "== $text" -ForegroundColor Cyan }
function Ask($question) {
    $answer = Read-Host "$question [y/N]"
    return ($answer -match '^(y|yes)$')
}
function Download($url, $dest) {
    Say "  Downloading $url"
    Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
}
function RunChecked($exe, $arguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'   # PowerShell 5.1 treats native stderr output as an error otherwise
    try { & $exe @arguments; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
    if ($code -ne 0) { throw "Command failed ($code): $exe $($arguments -join ' ')" }
}
function Probe($exe, $arguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $exe @arguments 2>&1 | Out-Null; return ($LASTEXITCODE -eq 0) } finally { $ErrorActionPreference = $old }
}
function RunElevated($script) {
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    try {
        Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile', '-EncodedCommand', $encoded
        return $true
    } catch {
        Say '  Administrator permission was not given.' 'Yellow'
        return $false
    }
}
function RuleExists($name) {
    return (Probe 'netsh' @('advfirewall', 'firewall', 'show', 'rule', "name=$name"))
}
function Remove-FirewallRules {
    $cmds = $RuleNames | ForEach-Object { "netsh advfirewall firewall delete rule name=`"$_`"" }
    return (RunElevated ($cmds -join '; '))
}
function Add-FirewallRules($root) {
    $cmds = @()
    foreach ($exe in 'python.exe', 'pythonw.exe') {
        $prog = Join-Path $root "python\$exe"
        $cmds += "netsh advfirewall firewall add rule name=`"Project Companion block outbound ($exe)`" dir=out action=block program=`"$prog`" enable=yes"
    }
    return (RunElevated ($cmds -join '; '))
}
function Test-Online($py) {
    return (Probe $py @('-c', "import urllib.request; urllib.request.urlopen('https://pypi.org/simple/pip/', timeout=20)"))
}
function NewShortcut($path, $root) {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = Join-Path $root 'python\pythonw.exe'
    $link.Arguments = '"' + (Join-Path $root 'main.py') + '"'
    $link.WorkingDirectory = $root
    $link.Description = 'Project Companion - offline voice companion'
    $icon = Join-Path $root 'assets\icon.ico'
    if (Test-Path $icon) { $link.IconLocation = $icon }
    $link.Save()
}


# ---------------------------------------------------------------- verification helpers
function Get-Sha256($path) { return (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() }

function Get-PreviousHash($name) {
    if (-not $script:LogFile -or -not (Test-Path $script:LogFile)) { return $null }
    $prev = Get-Content $script:LogFile | Where-Object { $_ -like "*  $name  *" } | Select-Object -Last 1
    if ($prev -and ($prev -match 'sha256=([0-9a-f]{64})')) { return $Matches[1] }
    return $null
}

function Write-VerifyLog($name, $url, $path, $hash, $verdict) {
    if (-not $script:LogFile) { return }
    $size = (Get-Item $path).Length
    $line = '{0}  {1}  {2} bytes  sha256={3}  {4}  {5}' -f (Get-Date -Format 's'), $name, $size, $hash, $verdict, $url
    Add-Content -Path $script:LogFile -Value $line -Encoding ASCII
}

# Pinned download: must match the expected SHA-256 exactly, otherwise it is deleted and the install stops.
function Confirm-Pinned($name, $url, $path, $expected) {
    $hash = Get-Sha256 $path
    if ($hash -ne $expected.ToLower()) {
        Write-VerifyLog $name $url $path $hash 'MISMATCH-DELETED'
        Remove-Item $path -Force
        throw "Checksum mismatch for $name. Expected $expected but got $hash. The file was deleted and nothing was installed from it."
    }
    Write-VerifyLog $name $url $path $hash 'pinned-ok'
    Say "  Verified $name (SHA-256 matches the pinned value)." 'Green'
}

# Download whose publisher gives no checksum we can rely on: record it, and warn if it changed since last time.
function Record-Download($name, $url, $path, $compare = $true) {
    $hash = Get-Sha256 $path
    Say ('  SHA-256 of {0}: {1}' -f $name, $hash)
    $prev = $null
    if ($compare) { $prev = Get-PreviousHash $name }
    if ($prev -and $prev -ne $hash) {
        Say '  WARNING: this file is different from the copy downloaded last time.' 'Yellow'
        Write-VerifyLog $name $url $path $hash 'CHANGED'
        if (-not (Ask 'Continue anyway?')) { Remove-Item $path -Force; throw "Cancelled: $name changed since the last install." }
        return
    }
    $verdict = 'recorded-first-time'
    if ($prev) { $verdict = 'same-as-before' }
    Write-VerifyLog $name $url $path $hash $verdict
}

# Refuse archives that would write outside their target folder ("zip slip").
function Test-ZipSafe($zip) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($zip)
    try {
        foreach ($entry in $archive.Entries) {
            $n = $entry.FullName
            if ($n -match '(^|[\\/])\.\.([\\/]|$)' -or $n -match '^[\\/]' -or $n -match '^[A-Za-z]:') { return $false }
        }
        return $true
    } finally { $archive.Dispose() }
}
function Expand-Safe($zip, $dest) {
    if (-not (Test-ZipSafe $zip)) { Remove-Item $zip -Force; throw 'The downloaded archive contains unsafe file paths. It was deleted.' }
    Expand-Archive $zip $dest -Force
}

# Compare every file listed in SHA256SUMS.txt with the real file. Returns $true only if all match.
function Test-Manifest($dir) {
    $manifest = Join-Path $dir 'SHA256SUMS.txt'
    if (-not (Test-Path $manifest)) { Say '  SHA256SUMS.txt is missing, so the app files cannot be verified.' 'Red'; return $false }
    $bad = @()
    $count = 0
    foreach ($line in (Get-Content $manifest)) {
        if ($line -match '^([0-9a-fA-F]{64})\s+(.+)$') {
            $expected = $Matches[1].ToLower()
            $rel = $Matches[2].Trim()
            $count++
            $file = Join-Path $dir ($rel -replace '/', [regex]::Escape([string][IO.Path]::DirectorySeparatorChar))
            if (-not (Test-Path $file)) { $bad += "MISSING   $rel"; continue }
            if ((Get-Sha256 $file) -ne $expected) { $bad += "MODIFIED  $rel" }
        }
    }
    Say ('  Checked {0} files. SHA256SUMS.txt itself has SHA-256 {1}' -f $count, (Get-Sha256 $manifest))
    if ($count -eq 0) { Say '  The manifest is empty.' 'Red'; return $false }
    if ($bad.Count -gt 0) { foreach ($b in $bad) { Say "    $b" 'Red' }; return $false }
    Say "  All $count app files match the manifest." 'Green'
    return $true
}

# The official Python binaries are code-signed by the Python Software Foundation.
function Test-PythonSignature($pyDir) {
    $ok = $true
    foreach ($f in 'python.exe', 'pythonw.exe') {
        $sig = Get-AuthenticodeSignature (Join-Path $pyDir $f)
        $who = 'no signature'
        if ($sig.SignerCertificate) { $who = $sig.SignerCertificate.Subject }
        if ($sig.Status -eq 'Valid' -and $who -match 'Python Software Foundation') {
            Say "  $f is signed by the Python Software Foundation (signature valid)." 'Green'
        } else {
            Say "  $f could NOT be verified (status: $($sig.Status); signer: $who)." 'Yellow'
            $ok = $false
        }
    }
    return $ok
}

function Install-Model($name, $url, $root, $prompt) {
    $dir = Join-Path $root "models\$name"
    if (Test-Path $dir) { Say '  Already installed.' 'Green'; return $true }
    if (-not (Ask $prompt)) { return $false }
    $zip = Join-Path $env:TEMP "pc-$name.zip"
    Download $url $zip
    Record-Download "Speech model $name" $url $zip
    New-Item -ItemType Directory -Force (Join-Path $root 'models') | Out-Null
    Expand-Safe $zip (Join-Path $root 'models')
    Remove-Item $zip -Force
    if (-not (Test-Path (Join-Path $dir 'am\final.mdl'))) {
        Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
        throw "The $name folder is incomplete after extracting (am\final.mdl is missing). It was removed."
    }
    Say '  Speech model ready (structure checked).' 'Green'
    return $true
}

function Do-Uninstall($root) {
    Step 'Uninstall'
    Say "Install folder: $root"
    if (Ask 'Remove the shortcuts?') {
        Remove-Item $StartMenu, $Desktop -Force -ErrorAction SilentlyContinue
        Say '  Shortcuts removed.' 'Green'
    }
    if ((RuleExists $RuleNames[0]) -or (RuleExists $RuleNames[1])) {
        if (Ask 'Remove the firewall block rules? (Windows will ask for administrator permission)') {
            $cmds = $RuleNames | ForEach-Object { "netsh advfirewall firewall delete rule name=`"$_`"" }
            if (RunElevated ($cmds -join '; ')) { Say '  Firewall rules removed.' 'Green' }
        }
    }
    if (Ask "Delete the private Python and speech model inside $root ? (your code and settings stay)") {
        Remove-Item (Join-Path $root 'python') -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $root 'models') -Recurse -Force -ErrorAction SilentlyContinue
        Say '  Removed.' 'Green'
    }
    Say 'Done.' 'Green'
}

try {
    if ($env:OS -ne 'Windows_NT') { throw 'This installer is for Windows only.' }
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'A 64-bit version of Windows is required.' }

    $root = $PSScriptRoot
    $haveApp = Test-Path (Join-Path $root 'main.py')
    if (-not $haveApp) { $root = Join-Path $env:LOCALAPPDATA 'ProjectCompanion\app' }

    if ($Uninstall) { Do-Uninstall $root; return }

    Say ''
    Say '  Project Companion installer' 'Cyan'
    Say '  ---------------------------'
    Say '  This installer downloads the extra software the app needs. It will ask before each download.'
    Say '  The app itself never uses the internet; only this installer does, and only with your consent.'
    Say ''
    Say '  What may be downloaded:'
    if (-not $haveApp) { Say '   1. The app files            github.com/xentrav/Project-Companion    (~1 MB)' }
    Say '   2. A private Python 3.12     python.org                              (~10 MB)'
    Say '   3. Python packages           pypi.org (PySide6, Vosk, etc.)          (~150 MB)'
    Say '   4. Offline speech model      alphacephei.com (Vosk, US English)      (~40 MB)'
    Say '   5. Optional: a more accurate speech model (asked separately)           (~130 MB)'
    Say '  Everything installs inside one folder, with no system changes and no administrator rights.'
    Say "  Install folder: $root"
    Say '  Verification: app files are checked against SHA256SUMS.txt, get-pip.py against a pinned SHA-256,'
    Say '  Python against its publisher signature, and every download is logged in install-verification.txt.'
    Say ''
    if (-not (Ask 'Do you want to continue and be asked about each download?')) {
        Say 'Cancelled. Nothing was downloaded or changed.' 'Yellow'
        return
    }
    New-Item -ItemType Directory -Force $root | Out-Null
    $script:LogFile = Join-Path $root 'install-verification.txt'
    Add-Content -Path $script:LogFile -Value ('=== Installer run {0} ===' -f (Get-Date -Format 's')) -Encoding ASCII

    # 1. App files
    if (-not $haveApp) {
        Step 'App files'
        if (-not (Ask "Download the app files from GitHub into $root ?")) { throw 'The app files are required. Cancelled.' }
        $tmp = Join-Path $env:TEMP 'pc-app.zip'
        $tmpDir = Join-Path $env:TEMP 'pc-app'
        Remove-Item $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
        Download $RepoZipUrl $tmp
        Record-Download 'App files (GitHub zip)' $RepoZipUrl $tmp $false
        Expand-Safe $tmp $tmpDir
        $srcDir = Join-Path $tmpDir 'Project-Companion-main'
        Step 'Verifying the downloaded app files'
        if (-not (Test-Manifest $srcDir)) {
            Remove-Item $tmp, $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
            throw 'The downloaded app files do not match SHA256SUMS.txt, so nothing was installed.'
        }
        Copy-Item (Join-Path $srcDir '*') $root -Recurse -Force
        Remove-Item $tmp, $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
        Say '  App files ready.' 'Green'
    } else {
        Step 'Verifying the app files in this folder'
        if (-not (Test-Manifest $root)) {
            Say '  Some files differ from the official release (you may have edited them on purpose).' 'Yellow'
            if (-not (Ask 'Continue anyway?')) { throw 'Cancelled: the app files did not match the manifest.' }
        }
    }

    $py = Join-Path $root 'python\python.exe'

    # 2. Private Python
    Step 'Private Python 3.12'
    if (Test-Path $py) {
        Say '  Already installed.' 'Green'
    } else {
        if (-not (Ask 'Download Python 3.12 (embeddable, ~10 MB) from python.org into the app folder?')) { throw 'Python is required. Cancelled.' }
        $zip = Join-Path $env:TEMP 'pc-python.zip'
        Download $PythonUrl $zip
        Record-Download 'Python 3.12.8 embeddable zip' $PythonUrl $zip
        Expand-Safe $zip (Join-Path $root 'python')
        Remove-Item $zip -Force
        if (-not (Test-PythonSignature (Join-Path $root 'python'))) {
            if (-not (Ask 'Python could not be verified as the official build. Continue anyway? (No removes it)')) {
                Remove-Item (Join-Path $root 'python') -Recurse -Force -ErrorAction SilentlyContinue
                throw 'Cancelled: the downloaded Python could not be verified.'
            }
        }
        $pth = Get-ChildItem (Join-Path $root 'python') -Filter '*._pth' | Select-Object -First 1
        $lines = Get-Content $pth.FullName
        $lines = $lines | ForEach-Object { if ($_ -match '^\s*#\s*import site') { 'import site' } else { $_ } }
        $lines += '..'
        Set-Content -Path $pth.FullName -Value $lines -Encoding ASCII
        Say '  Python ready.' 'Green'
    }

    # 3. Packages
    Step 'Python packages'
    if (Probe $py @('-c', 'import PySide6, vosk, sounddevice, pyttsx3, pyautogui, pyperclip, pywinauto')) {
        Say '  Already installed.' 'Green'
    } else {
        Say '  Will install from pypi.org: PySide6-Essentials, vosk, sounddevice, numpy, pyttsx3, pyautogui, pyperclip, PyGetWindow, pywinauto (+ pip itself).'
        if (-not (Ask 'Download and install these packages (~150 MB)?')) { throw 'The packages are required. Cancelled.' }
        if (-not (Test-Online $py)) {
            if ((RuleExists $RuleNames[0]) -or (RuleExists $RuleNames[1])) {
                Say '  A firewall block from an earlier install is stopping the app''s Python from downloading.' 'Yellow'
                Say '  (Windows reports this as error 10013.) The block can be removed for the install and put back afterwards.'
                if (-not (Ask 'Temporarily remove the firewall block? (needs administrator permission)')) { throw 'Cannot download while the firewall block is active. Cancelled.' }
                if (-not (Remove-FirewallRules)) { throw 'Could not remove the firewall rules (administrator permission is needed).' }
                $script:reAdd = $true
                if (-not (Test-Online $py)) { throw 'Python still cannot reach the internet. Check your connection and any other firewall or antivirus.' }
            } else {
                throw "Python is being blocked from the internet by something other than this installer (Windows Firewall or antivirus). Allow $py through the firewall for the install, then run the installer again."
            }
        }
        if (-not (Probe $py @('-m', 'pip', '--version'))) {
            $getpip = Join-Path $env:TEMP 'get-pip.py'
            Download $GetPipUrl $getpip
            Confirm-Pinned 'get-pip.py (pinned commit)' $GetPipUrl $getpip $GetPipSha256
            RunChecked $py @($getpip, '--no-warn-script-location')
            Remove-Item $getpip -Force
        }
        # Some packages (pyautogui and helpers) are source-only. The embeddable Python cannot use pip's
        # isolated build environment, so install the build tools first and build without isolation.
        RunChecked $py @('-m', 'pip', 'install', 'setuptools<81', 'wheel', '--no-warn-script-location')
        RunChecked $py @('-m', 'pip', 'install', '--no-build-isolation', '-r', (Join-Path $root 'requirements.txt'), '--no-warn-script-location')
        Say '  Packages installed.' 'Green'
    }

    # 4. Speech model
    Step 'Offline speech model'
    $haveAnyModel = (Test-Path (Join-Path $root "models\$ModelName")) -or (Test-Path (Join-Path $root "models\$BigModelName"))
    if ($haveAnyModel) {
        Say '  A speech model is already installed.' 'Green'
    } elseif (-not (Install-Model $ModelName $ModelUrl $root 'Download the Vosk US-English speech model (~40 MB) from alphacephei.com?')) {
        throw 'A speech model is required. Cancelled.'
    }

    # 4b. Optional more accurate model
    Step 'More accurate speech model (optional)'
    Say '  The default model is small and can mishear words. This one is noticeably more accurate.'
    Say '  The app uses it automatically when it is installed (Settings > Speech model can override).'
    $null = Install-Model $BigModelName $BigModelUrl $root 'Download the more accurate speech model (~130 MB) from alphacephei.com?'

    # Optional: shortcuts
    Step 'Shortcuts'
    if (Ask 'Create a Start-menu shortcut?') { NewShortcut $StartMenu $root; Say '  Start-menu shortcut created.' 'Green' }
    if (Ask 'Create a desktop shortcut?') { NewShortcut $Desktop $root; Say '  Desktop shortcut created.' 'Green' }

    # Optional: firewall
    Step 'Block internet access for the app (recommended)'
    Say '  Adds Windows Firewall rules that block outbound connections for the app''s private Python.'
    Say '  This is a hard guarantee that does not depend on the app''s own code. It needs administrator permission.'
    $wantBlock = $script:reAdd
    if ($wantBlock) { Say '  Restoring the firewall block you had before.' }
    elseif (Ask 'Add the firewall block rules now?') { $wantBlock = $true }
    if ($wantBlock) {
        $null = Add-FirewallRules $root
        if (RuleExists $RuleNames[0]) { Say '  Firewall rules added.' 'Green'; $script:reAdd = $false }
        else { Say '  The rules were not added (permission declined?).' 'Yellow' }
    }

    Say ''
    Say "Verification log: $($script:LogFile)" 'Cyan'
    Say 'Installed. Start Project Companion from the shortcut, or run:' 'Green'
    Say "  `"$py`" `"$(Join-Path $root 'main.py')`""
    Say 'Then right-click its tray icon and tick "Listening enabled".'
}
catch {
    Say ''
    Say "Installer stopped: $($_.Exception.Message)" 'Red'
}
finally {
    if ($script:reAdd) {
        Say ''
        Say 'Restoring the internet block for the app...' 'Yellow'
        $null = Add-FirewallRules $root
        if (RuleExists $RuleNames[0]) { Say 'Firewall block restored.' 'Green'; $script:reAdd = $false }
        else { Say 'WARNING: the firewall block is NOT active. Run the installer again and accept the firewall step.' 'Red' }
    }
}
