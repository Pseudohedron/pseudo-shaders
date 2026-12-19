param(
    [string]$Fxc = "fxc.exe",
    [string]$OutputDir = "build/soft-body-fluids-shaders"
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    New-Item -ItemType Directory -Force $OutputDir | Out-Null
    $includes = @("/I", "$root/package/Shaders")
    Get-ChildItem "$root/features" -Directory | ForEach-Object {
        if (Test-Path "$($_.FullName)/Shaders") { $includes += @("/I", "$($_.FullName)/Shaders") }
    }
    $cases = [System.Collections.Generic.List[object]]::new()
    function Add-Case($name, $file, $profile, $entry, $defines) {
        $cases.Add(@{ Name=$name; File=$file; Profile=$profile; Entry=$entry; Defines=$defines })
    }
    $lighting = "package/Shaders/Lighting.hlsl"
    $utility = "package/Shaders/Utility.hlsl"
    $effect = "package/Shaders/Effect.hlsl"
    $fluids = "features/Body Fluids/Shaders/BodyFluids"
    $skin = @("SKINNED", "FACEGEN_RGB_TINT")
    $features = @("BODY_FLUIDS", "SOFT_BODY", "CS_SKIN", "WETNESS_EFFECTS", "DYNAMIC_CUBEMAPS", "SKYLIGHTING", "LIGHT_LIMIT_FIX", "SSS", "VANILLA_FRESNEL", "NIGHT_EYE")
    foreach ($reverse in @($false, $true)) {
        $depth = @()
        if ($reverse) { $depth = @("REVERSE_Z") }
        $tag = if ($reverse) { "reverse" } else { "standard" }
        Add-Case "lighting-vs-$tag" $lighting "vs_5_0" "main" (@("VSHADER", "SOFT_BODY") + $skin + $depth)
        Add-Case "lighting-hs-$tag" $lighting "hs_5_0" "main" (@("HULLSHADER", "SOFT_BODY") + $skin + $depth)
        Add-Case "lighting-ds-$tag" $lighting "ds_5_0" "main" (@("DOMAINSHADER", "SOFT_BODY") + $skin + $depth)
        Add-Case "atlas-vs-$tag" $lighting "vs_5_0" "AtlasMain" (@("VSHADER", "SOFT_BODY", "BODY_FLUIDS_ATLAS") + $skin + $depth)
        Add-Case "strand-vs-$tag" $lighting "vs_5_0" "StrandMain" (@("VSHADER", "SOFT_BODY", "BODY_FLUIDS_STRAND") + $skin + $depth)
        foreach ($material in @("vanilla", "pbr")) {
            $pbr = @()
            if ($material -eq "pbr") { $pbr = @("TRUE_PBR") }
            Add-Case "film-ps-$material-$tag" $lighting "ps_5_0" "main" (@("PSHADER", "DEFERRED") + $skin + $features + $depth + $pbr)
            Add-Case "volume-ps-$material-$tag" $lighting "ps_5_0" "main" (@("PSHADER", "DEFERRED", "BODY_FLUIDS_VOLUME") + $skin + $features + $depth + $pbr)
            Add-Case "optics-ps-$material-$tag" $lighting "ps_5_0" "main" (@("PSHADER", "BODY_FLUIDS_VOLUME", "BODY_FLUIDS_OPTICS") + $skin + $features + $depth + $pbr)
        }
        foreach ($pass in @("RENDER_DEPTH", "RENDER_SHADOWMAP", "RENDER_SHADOWMAP_CLAMPED")) {
            $passDefines = @($pass)
            if ($pass -eq "RENDER_SHADOWMAP_CLAMPED") { $passDefines += "RENDER_SHADOWMAP" }
            foreach ($stage in @("vs", "hs", "ds")) {
                $stageDefine = @{ vs="VSHADER"; hs="HULLSHADER"; ds="DOMAINSHADER" }[$stage]
                Add-Case "utility-$stage-$pass-$tag" $utility "${stage}_5_0" "main" (@($stageDefine, "SOFT_BODY", "SOFT_BODY_UTILITY_CURVE", "SKINNED", "ALPHA_TEST", "VC", "TEXTURE", "SHADOWFILTER=0") + $passDefines + $depth)
            }
        }
        Add-Case "effect-vs-$tag" $effect "vs_5_0" "main" (@("VSHADER", "SOFT_BODY", "SKINNED", "MOTIONVECTORS_NORMALS", "TEXTURE", "TEXCOORD", "NORMALS") + $depth)
        Add-Case "transmission-$tag" "$fluids/Transmission.cs.hlsl" "cs_5_0" "main" $depth
    }
    foreach ($entry in @("main", "Probe", "Ground")) {
        Add-Case "landing-$entry" "$fluids/Land.cs.hlsl" "cs_5_0" $entry @()
    }
    Add-Case "splat" "$fluids/Splat.cs.hlsl" "cs_5_0" "main" @()
    Add-Case "atlas-ps" "$fluids/Atlas.ps.hlsl" "ps_5_0" "main" @()
    Add-Case "owner-ps" "$fluids/Owner.ps.hlsl" "ps_5_0" "main" @()
    foreach ($file in @($lighting, $utility, $effect)) {
        Add-Case "vr-$([IO.Path]::GetFileNameWithoutExtension($file))" $file "vs_5_0" "main" @("VSHADER", "VR", "REVERSE_Z", "SOFT_BODY", "BODY_FLUIDS", "SKINNED", "SHADOWFILTER=0", "RENDER_DEPTH", "TEXTURE", "TEXCOORD")
    }
    $failed = @()
    foreach ($case in $cases) {
        $defines = @()
        foreach ($define in $case.Defines) { $defines += @("/D", $define) }
        if ($case.Profile -eq "cs_5_0") { $defines += @("/D", "COMPUTESHADER") }
        & $Fxc /nologo /T $case.Profile /E $case.Entry /O1 /Fo "$OutputDir/$($case.Name).cso" @includes @defines $case.File
        if ($LASTEXITCODE -ne 0) { $failed += $case.Name }
    }
    if ($failed.Count) { throw "Shader cases failed: $($failed -join ', ')" }
    Write-Host "Passed $($cases.Count) Soft Body / Body Fluids shader cases."
} finally { Pop-Location }
