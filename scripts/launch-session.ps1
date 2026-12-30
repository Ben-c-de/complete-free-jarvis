# Jarvis — Launch Session (Windows)

# Load config
$ROOT = Split-Path $PSScriptRoot -Parent
$config = Get-Content (Join-Path $ROOT "config.json") -Raw -Encoding UTF8 | ConvertFrom-Json

# Load assemblies
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinPos {
    [DllImport("user32.dll")]
    public static extern bool MoveWindow(IntPtr hWnd, int X, int Y, int W, int H, bool repaint);
    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
"@

function Snap-Window($proc, $x, $y, $w, $h) {
    if ($proc) {
        [WinPos]::ShowWindow($proc.MainWindowHandle, 9) | Out-Null
        Start-Sleep -Milliseconds 200
        [WinPos]::MoveWindow($proc.MainWindowHandle, $x, $y, $w, $h, $true) | Out-Null
    }
}

$screenW = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Width
$screenH = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Height
$halfW = [math]::Floor($screenW / 2)
$halfH = [math]::Floor($screenH / 2)

# 1. Start server + optional apps (leere Eintraege werden uebersprungen)
$python = Join-Path $ROOT ".venv\Scripts\python.exe"
Start-Process $python -ArgumentList "server.py" -WorkingDirectory $ROOT -WindowStyle Minimized
if ($config.spotify_track) { Start-Process $config.spotify_track }
foreach ($app in $config.apps) { if ($app) { Start-Process $app } }

# Warten bis der Server bereit ist (max. 30 Sekunden)
foreach ($i in 1..30) {
    try { Invoke-WebRequest "http://127.0.0.1:8340" -UseBasicParsing -TimeoutSec 1 | Out-Null; break }
    catch { Start-Sleep -Seconds 1 }
}

# 2. Chrome with Jarvis + optional website
$urls = @("--autoplay-policy=no-user-gesture-required", "http://localhost:8340")
if ($config.browser_url) { $urls += $config.browser_url }
Start-Process "chrome" -ArgumentList $urls

# 3. Snap all windows into quadrants
Start-Sleep -Seconds 3

$vscode = Get-Process -Name "Code" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
Snap-Window $vscode 0 0 $halfW $halfH

$obsidian = Get-Process -Name "Obsidian" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
Snap-Window $obsidian $halfW 0 $halfW $halfH

$chrome = Get-Process -Name "chrome" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
Snap-Window $chrome 0 $halfH $halfW $halfH

$spotify = Get-Process -Name "Spotify" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
Snap-Window $spotify $halfW $halfH $halfW $halfH
