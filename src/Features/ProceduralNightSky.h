#pragma once

struct ProceduralNightSky : Feature
{
	struct Settings
	{
		bool enabled = false;
		float starIntensity = 1.0f;
		float starTwinkle = 0.25f;
		float shootingStarRate = 2.0f;
		float shootingStarIntensity = 1.0f;
		int galaxySource = 0;
		float galaxyIntensity = 1.0f;
		float galaxyDust = 1.0f;
		int galaxyStyle = 0;
		float galaxyMoonWashout = 1.0f;
		bool showConstellations = false;
	};

	enum class StarsLayer : uint8_t { StarField, Galaxy, Constellations };

	struct alignas(16) PerFrameData
	{
		uint enabled;
		float starIntensity;
		float starTwinkle;
		float radianceLimit;
		float galaxyIntensity;
		float galaxyDust;
		uint galaxyProcedural;
		uint galaxyStyle;
		float3 shootingStarHead;
		float shootingStarIntensity;
		float3 shootingStarTail;
		float shootingStarWidth;
	};
	STATIC_ASSERT_ALIGNAS_16(PerFrameData);
	static_assert(sizeof(PerFrameData) == 64);
	static_assert(offsetof(PerFrameData, galaxyIntensity) == 16);
	static_assert(offsetof(PerFrameData, shootingStarHead) == 32);
	static_assert(offsetof(PerFrameData, shootingStarTail) == 48);

	Settings settings;
	virtual inline std::string GetName() override { return "Procedural Night Sky"; }
	virtual std::string GetDisplayName() override { return T("feature.procedural_night_sky.name", "Procedural Night Sky"); }
	virtual inline std::string GetShortName() override { return "ProceduralNightSky"; }
	virtual std::string_view GetCategory() const override { return FeatureCategories::kSky; }
	virtual inline std::string_view GetShaderDefineName() override { return "PROCEDURAL_NIGHT_SKY"; }
	virtual inline bool HasShaderDefine(RE::BSShader::Type shaderType) override { return shaderType == RE::BSShader::Type::Sky; }
	virtual std::pair<std::string, std::vector<std::string>> GetFeatureSummary() override
	{
		return {
			T("feature.procedural_night_sky.description", "Replaces vanilla stars with procedural stars and a customizable Milky Way."),
			{ T("feature.procedural_night_sky.key_feature_1", "Stars with natural brightness and color that stay sharp at any resolution"),
				T("feature.procedural_night_sky.key_feature_3", "Follows vanilla star fading, moons, clouds and reflections"),
				T("feature.procedural_night_sky.key_feature_4", "Occasional shooting stars across clear night skies"),
				T("feature.procedural_night_sky.key_feature_5", "A Milky Way from the game's sky texture, or a procedural one with star clouds and dust lanes") }
		};
	}
	virtual void Reset() override;
	virtual void DrawSettings() override;
	virtual void LoadSettings(json& o_json) override;
	virtual void SaveSettings(json& o_json) override;
	virtual void RestoreDefaultSettings() override;
	PerFrameData GetCommonBufferData() const;
	std::optional<StarsLayer> GetStarsLayer(const RE::BSGeometry* a_geometry) const;

private:
	struct ShootingStar
	{
		float3 start;
		float3 direction;
		float speed = 0.0f;
		float life = 0.0f;
		float age = 0.0f;
		float trail = 0.0f;
		float width = 0.0f;
		float brightness = 0.0f;
	};
	struct StarsShape
	{
		RE::BSGeometry* geometry = nullptr;
		StarsLayer layer = StarsLayer::Galaxy;
	};
	float GetMoonWashout(const RE::Sky* a_sky) const;
	void UpdateStarsLayers();
	void UpdateShootingStar();
	void SpawnShootingStar();
	float NextShootingStarRandom();
	std::vector<StarsShape> starsShapes;
	std::vector<RE::BSGeometry*> culledStarsShapes;
	ShootingStar shootingStar;
	float shootingStarTimer = 20.0f;
	uint32_t shootingStarSeed = 0x6D2B79F5u;
};
