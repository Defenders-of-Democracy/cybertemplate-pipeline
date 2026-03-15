# FSL-018: Extract key frames from screen recordings using ffmpeg
# Operator: Claude Code
# Purpose: Scene-change detection to extract unique frames showing Prisma Studio tables
# Input: rawdata/screenrecordings/*.mp4 (33 videos, ~783 MB)
# Output: scripts/audit_results/frames/<video_id>/ directories with PNG frames

$ErrorActionPreference = "Continue"

$videoDir = "rawdata/screenrecordings"
$outBase = "D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\frames"
$manifestPath = "D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\frame_manifest.json"

# ffmpeg path
$ffmpeg = "C:\Users\amand\AppData\Local\Microsoft\WinGet\Packages\yt-dlp.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-N-123074-g4e32fb4c2a-win64-gpl\bin\ffmpeg.exe"

if (-not (Test-Path $outBase)) { New-Item -ItemType Directory -Path $outBase -Force | Out-Null }

# Get all MP4 files
$videos = Get-ChildItem -Path $videoDir -Filter "*.mp4" | Sort-Object Name
Write-Host "Found $($videos.Count) videos" -ForegroundColor Cyan

$manifest = @()
$totalFrames = 0

foreach ($video in $videos) {
    # Extract video ID from filename [ID] pattern
    if ($video.Name -match '\[([^\]]+)\]') {
        $videoId = $Matches[1]
    } else {
        $videoId = $video.BaseName -replace '[^a-zA-Z0-9]', '_'
    }

    $frameDir = Join-Path $outBase $videoId
    if (-not (Test-Path $frameDir)) { New-Item -ItemType Directory -Path $frameDir -Force | Out-Null }

    # Check if already extracted
    $existingFrames = Get-ChildItem -Path $frameDir -Filter "*.png" -ErrorAction SilentlyContinue
    if ($existingFrames.Count -gt 0) {
        Write-Host "  SKIP $videoId - already has $($existingFrames.Count) frames" -ForegroundColor Yellow
        $manifest += @{
            video_id = $videoId
            title = $video.BaseName
            frame_count = $existingFrames.Count
            frame_dir = $frameDir
            status = "cached"
        }
        $totalFrames += $existingFrames.Count
        continue
    }

    Write-Host "  Processing: $($video.Name.Substring(0, [Math]::Min(80, $video.Name.Length)))..." -ForegroundColor White

    # Strategy: Scene detection (threshold 0.15 for screen recordings - they change less)
    # + interval sampling every 5 seconds as fallback
    # Combined: take a frame when scene changes OR every 5s, whichever is less frequent
    # For Prisma Studio recordings, scene changes = scrolling/clicking = new data visible

    # Pass 1: Scene detection frames (captures scrolling, tab switches, popup opens)
    $sceneArgs = @(
        "-i", "`"$($video.FullName)`""
        "-vf", "select='gt(scene,0.08)',showinfo"
        "-vsync", "vfr"
        "-frame_pts", "1"
        "`"$frameDir\scene_%04d.png`""
    )

    # Pass 2: Interval frames every 3 seconds (catches slow scrolls scene detection misses)
    $intervalArgs = @(
        "-i", "`"$($video.FullName)`""
        "-vf", "fps=1/3"
        "-vsync", "vfr"
        "`"$frameDir\interval_%04d.png`""
    )

    # Run scene detection
    $sceneCmd = "& `"$ffmpeg`" -y -i `"$($video.FullName)`" -vf `"select='gt(scene,0.08)'`" -vsync vfr `"$frameDir\scene_%04d.png`" 2>&1"
    try {
        $output = Invoke-Expression $sceneCmd
        $sceneCount = (Get-ChildItem -Path $frameDir -Filter "scene_*.png" -ErrorAction SilentlyContinue).Count
    } catch {
        $sceneCount = 0
        Write-Host "    Scene detection failed: $($_.Exception.Message)" -ForegroundColor Red
    }

    # Run interval sampling
    $intervalCmd = "& `"$ffmpeg`" -y -i `"$($video.FullName)`" -vf `"fps=1/3`" -vsync vfr `"$frameDir\interval_%04d.png`" 2>&1"
    try {
        $output = Invoke-Expression $intervalCmd
        $intervalCount = (Get-ChildItem -Path $frameDir -Filter "interval_*.png" -ErrorAction SilentlyContinue).Count
    } catch {
        $intervalCount = 0
        Write-Host "    Interval sampling failed: $($_.Exception.Message)" -ForegroundColor Red
    }

    $frameCount = $sceneCount + $intervalCount
    Write-Host "    -> $sceneCount scene + $intervalCount interval = $frameCount frames" -ForegroundColor Green

    $manifest += @{
        video_id = $videoId
        title = $video.BaseName
        frame_count = $frameCount
        scene_frames = $sceneCount
        interval_frames = $intervalCount
        frame_dir = $frameDir
        status = "extracted"
    }
    $totalFrames += $frameCount
}

Write-Host "`n=== Frame Extraction Complete ===" -ForegroundColor Cyan
Write-Host "Total videos: $($videos.Count)"
Write-Host "Total frames: $totalFrames"
Write-Host "Output: $outBase"

# Save manifest
$manifest | ConvertTo-Json -Depth 3 | Out-File $manifestPath -Encoding UTF8
Write-Host "Manifest: $manifestPath"

# Deduplicate frames using perceptual hashing (file size as proxy)
# Frames with identical sizes within a video are likely duplicates
Write-Host "`n=== Deduplication Pass ===" -ForegroundColor Cyan
$dupsRemoved = 0
foreach ($entry in $manifest) {
    $dir = $entry.frame_dir
    if (-not (Test-Path $dir)) { continue }

    $frames = Get-ChildItem -Path $dir -Filter "*.png" | Sort-Object Length, Name
    $seen = @{}
    foreach ($f in $frames) {
        # Use file size + rough bucket as dedup key (within 5KB = likely same content)
        $sizeKey = [Math]::Floor($f.Length / 5000)
        if ($seen.ContainsKey($sizeKey)) {
            Remove-Item $f.FullName -Force
            $dupsRemoved++
        } else {
            $seen[$sizeKey] = $f.Name
        }
    }
}
Write-Host "Removed $dupsRemoved likely duplicate frames"
Write-Host "Final frame count: $($totalFrames - $dupsRemoved)"
