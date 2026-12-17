# Project Companion installer (Windows 10/11, PowerShell 5.1+).
# Nothing is downloaded until you say yes to that specific item.
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoZipUrl = 'https://github.com/xentrav/Project-Companion/archive/refs/heads/main.zip'
$PythonUrl  = 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip'
$GetPipUrl  = 'https://bootstrap.pypa.io/get-pip.py'
$ModelUrl   = 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'
$ModelName  = 'vosk-model-small-en-us-0.15'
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
    Say '  Everything installs inside one folder, with no system changes and no administrator rights.'
    Say "  Install folder: $root"
    Say ''
    if (-not (Ask 'Do you want to continue and be asked about each download?')) {
        Say 'Cancelled. Nothing was downloaded or changed.' 'Yellow'
        return
    }

    # 1. App files
    if (-not $haveApp) {
        Step 'App files'
        if (-not (Ask "Download the app files from GitHub into $root ?")) { throw 'The app files are required. Cancelled.' }
        $tmp = Join-Path $env:TEMP 'pc-app.zip'
        $tmpDir = Join-Path $env:TEMP 'pc-app'
        Remove-Item $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
        Download $RepoZipUrl $tmp
        Expand-Archive $tmp $tmpDir -Force
        New-Item -ItemType Directory -Force $root | Out-Null
        Copy-Item (Join-Path $tmpDir 'Project-Companion-main\*') $root -Recurse -Force
        Remove-Item $tmp, $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
        Say '  App files ready.' 'Green'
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
        Expand-Archive $zip (Join-Path $root 'python') -Force
        Remove-Item $zip -Force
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
    $modelDir = Join-Path $root "models\$ModelName"
    if (Test-Path $modelDir) {
        Say '  Already installed.' 'Green'
    } else {
        if (-not (Ask 'Download the Vosk US-English speech model (~40 MB) from alphacephei.com?')) { throw 'The speech model is required. Cancelled.' }
        $zip = Join-Path $env:TEMP 'pc-model.zip'
        Download $ModelUrl $zip
        New-Item -ItemType Directory -Force (Join-Path $root 'models') | Out-Null
        Expand-Archive $zip (Join-Path $root 'models') -Force
        Remove-Item $zip -Force
        if (-not (Test-Path $modelDir)) { throw 'The model folder was not found after extracting.' }
        Say '  Speech model ready.' 'Green'
    }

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
