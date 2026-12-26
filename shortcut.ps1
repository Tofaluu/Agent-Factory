# Puts "Agent factory" on the desktop. Run once: powershell -ExecutionPolicy Bypass -File shortcut.ps1
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Agent factory.lnk'))
$link.TargetPath = Join-Path $here '.venv\Scripts\pythonw.exe'
$link.Arguments = '-m factory'
$link.WorkingDirectory = $here
$link.IconLocation = Join-Path $here 'factory\icon.ico'
$link.Description = 'See what the agents are doing'
$link.Save()
Write-Output $link.FullName
