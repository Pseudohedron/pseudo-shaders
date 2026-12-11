#ifndef RC_ENVIRONMENT_HLSLI
#define RC_ENVIRONMENT_HLSLI

#include "Common/Color.hlsli"
#include "Common/ColorManagement.hlsli"
#include "Common/Spherical Harmonics/SphericalHarmonics.hlsli"

#if defined(SKYLIGHTING)
#	define SKYLIGHTING_PROBE_REGISTER t13
#	include "Skylighting/Skylighting.hlsli"
#endif

#if defined(IBL)
#	include "IBL/IBL.hlsli"
#endif

struct Environment
{
	sh2 visibility;
	float fade;
	bool skylit;
	bool ibl;
	float3 positionMS;
};

Environment LoadEnvironment(float3 positionMS, float3 normalWS)
{
	Environment e;
	e.visibility = 0;
	e.fade = 0;
	e.skylit = false;
	e.ibl = false;
	e.positionMS = positionMS;
#if defined(SKYLIGHTING)
	[branch] if ((EnvFlags & kEnvSkylighting) != 0 && !SharedData::InInterior)
	{
		e.visibility = Skylighting::Sample(positionMS, normalWS);
		e.fade = Skylighting::GetFadeOutFactor(positionMS);
		e.skylit = true;
	}
#endif
#if defined(IBL)
	e.ibl = (EnvFlags & kEnvIBL) != 0 && SharedData::iblSettings.EnableIBL != 0;
#endif
	return e;
}

// Light arriving from direction d, as the game's ambient term would light a surface facing d; linear.
float3 EnvironmentRadiance(Environment e, float3 d)
{
	float visibility = 1.0;
#if defined(SKYLIGHTING)
	if (e.skylit)
		visibility = Skylighting::EvaluateDiffuse(e.visibility, d, e.fade);
#endif
	const float3 ambient = Color::Ambient(max(0, SharedData::GetAmbient(d)));
	float3 radiance = ColorManagement::SceneColor::ScaleByLinear(ambient, visibility);
#if defined(IBL)
	// The IBL SH is projected along -direction, as the deferred composite does.
	if (e.ibl)
		radiance = ImageBasedLighting::GetDiffuseIBLOccluded(ambient, -d, visibility, e.positionMS);
#endif
	return ColorManagement::SceneToLinear(radiance);
}

#endif
