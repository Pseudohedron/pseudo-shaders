#include "Common/ReverseZ.hlsli"

RWTexture2D<float> BlendedDepthTexture : register(u0);
RWTexture2D<unorm float> BlendedDepthTexture16 : register(u1);
RWTexture2D<float> MainDepthCopy : register(u2);  // R32_FLOAT snapshot replaces CopyResource(terrainDepth <- mainDepth)

Texture2D<SCENE_DEPTH_FORMAT> MainDepthTexture : register(t0);
#if !defined(MERGE)
Texture2D<SCENE_DEPTH_FORMAT> TerrainDepthTexture : register(t1);
#endif

[numthreads(8, 8, 1)] void main(uint3 DTid : SV_DispatchThreadID) {
#if defined(MERGE)
	// Read the accumulator through its UAV to avoid overlapping SRV/UAV bindings.
	float other = BlendedDepthTexture[DTid.xy];
#else
	float other = TerrainDepthTexture[DTid.xy];
#endif
	float mainDepth = MainDepthTexture[DTid.xy];
	float mixedDepth = FrameBuffer::NearerDepth(mainDepth, other);
	BlendedDepthTexture[DTid.xy] = mixedDepth;
	BlendedDepthTexture16[DTid.xy] = mixedDepth;
	MainDepthCopy[DTid.xy] = mainDepth;
}
