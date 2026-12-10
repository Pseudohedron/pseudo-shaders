#include "ProceduralNightSky.h"

#include "Globals.h"
#include "ShaderCache.h"
#include "Utils/Moon.h"
#include "Utils/Sun.h"
#include "Utils/UI.h"

#define I18N_KEY_PREFIX "feature.procedural_night_sky."

NLOHMANN_DEFINE_TYPE_NON_INTRUSIVE_WITH_DEFAULT(
	ProceduralNightSky::Settings, enabled, starIntensity, starTwinkle, shootingStarRate,
	shootingStarIntensity, galaxySource, galaxyIntensity, galaxyDust, galaxyStyle,
	galaxyMoonWashout, showConstellations)

namespace
{
	enum GalaxySourceChoice : int { kGalaxyTexture, kGalaxyProcedural, kGalaxySourceCount };
	enum GalaxyStyleChoice : int { kGalaxyNatural, kGalaxyAstrophoto, kGalaxyNeighbour, kGalaxyStyleCount };
	constexpr float kMasserWashoutWeight = 1.0f;
	constexpr float kSecundaWashoutWeight = 0.5f;
	constexpr float kMaxMoonWashout = 0.85f;

	float GetMoonBrightness(const RE::Moon* a_moon)
	{
		if (!a_moon || !a_moon->root || !a_moon->moonMesh)
			return 0.0f;
		const auto flags = a_moon->root->GetFlags();
		if (flags.none(RE::NiAVObject::Flag::kDisplayObject) || flags.any(RE::NiAVObject::Flag::kHidden))
			return 0.0f;
		auto up = Util::Moon::GetFacingAxis(a_moon->root->local.rotate);
		if (up.Unitize() <= FLT_EPSILON)
			return 0.0f;
		const auto prop = skyrim_cast<RE::BSSkyShaderProperty*>(a_moon->moonMesh->GetGeometryRuntimeData().shaderProperty.get());
		if (!prop)
			return 0.0f;
		const auto tex = prop->GetBaseTexture();
		const float phase = Util::Moon::GetPhaseIntensityFactor(Util::Moon::GetPhaseFromTexture(tex ? tex->name.c_str() : nullptr));
		const float lit = phase * std::clamp(prop->kBlendColor.alpha, 0.0f, 1.0f);
		const float elevation = std::clamp((up.z + 0.05f) / 0.25f, 0.0f, 1.0f);
		return lit * elevation * elevation * (3.0f - 2.0f * elevation);
	}

	bool ContainsNoCase(std::string_view a_text, std::string_view a_word)
	{
		return !std::ranges::search(a_text, a_word, [](char a_left, char a_right) {
			return std::tolower(static_cast<unsigned char>(a_left)) == std::tolower(static_cast<unsigned char>(a_right));
		}).empty();
	}

	std::optional<ProceduralNightSky::StarsLayer> ClassifyStarsShape(RE::BSGeometry* a_geometry)
	{
		std::string_view texture;
		if (const auto* property = skyrim_cast<RE::BSSkyShaderProperty*>(a_geometry->GetGeometryRuntimeData().shaderProperty.get()); property && property->pBaseTexture)
			texture = property->pBaseTexture->name.c_str();
		const std::string_view shape = a_geometry->name.c_str();
		auto matches = [&](std::string_view a_word) { return ContainsNoCase(texture, a_word) || ContainsNoCase(shape, a_word); };
		if (matches("constellation"))
			return ProceduralNightSky::StarsLayer::Constellations;
		if (matches("galaxy") || matches("nebula") || matches("milky"))
			return ProceduralNightSky::StarsLayer::Galaxy;
		if (matches("star"))
			return ProceduralNightSky::StarsLayer::StarField;
		return std::nullopt;
	}
}

float ProceduralNightSky::GetMoonWashout(const RE::Sky* a_sky) const
{
	if (!a_sky || settings.galaxyMoonWashout <= 0.0f)
		return 1.0f;
	const float moonlight = GetMoonBrightness(a_sky->masser) * kMasserWashoutWeight + GetMoonBrightness(a_sky->secunda) * kSecundaWashoutWeight;
	return 1.0f - settings.galaxyMoonWashout * kMaxMoonWashout * std::min(moonlight, 1.0f);
}

ProceduralNightSky::PerFrameData ProceduralNightSky::GetCommonBufferData() const
{
	PerFrameData data{};
	if (!loaded || !settings.enabled)
		return data;
	data.enabled = true;
	data.starIntensity = settings.starIntensity;
	data.starTwinkle = settings.starTwinkle;
	data.galaxyIntensity = settings.galaxyIntensity * GetMoonWashout(globals::game::sky);
	data.galaxyDust = settings.galaxyDust;
	data.galaxyProcedural = settings.galaxySource == kGalaxyProcedural;
	data.galaxyStyle = static_cast<uint>(settings.galaxyStyle);
	data.radianceLimit = Util::Sun::GetMainTargetRadianceLimit();
	if (shootingStar.age < shootingStar.life) {
		const float headAngle = shootingStar.age * shootingStar.speed;
		const float tailAngle = std::max(headAngle - shootingStar.trail, 0.0f);
		const float progress = shootingStar.age / shootingStar.life;
		const float fadeIn = std::clamp(progress / 0.12f, 0.0f, 1.0f);
		const float fadeOut = std::clamp((1.0f - progress) / 0.3f, 0.0f, 1.0f);
		data.shootingStarHead = shootingStar.start * std::cos(headAngle) + shootingStar.direction * std::sin(headAngle);
		data.shootingStarTail = shootingStar.start * std::cos(tailAngle) + shootingStar.direction * std::sin(tailAngle);
		data.shootingStarIntensity = settings.shootingStarIntensity * shootingStar.brightness * fadeIn * fadeOut;
		data.shootingStarWidth = shootingStar.width;
	}
	return data;
}

float ProceduralNightSky::NextShootingStarRandom()
{
	shootingStarSeed ^= shootingStarSeed << 13;
	shootingStarSeed ^= shootingStarSeed >> 17;
	shootingStarSeed ^= shootingStarSeed << 5;
	return static_cast<float>(shootingStarSeed & 0xFFFFFFu) / 16777216.0f;
}

void ProceduralNightSky::SpawnShootingStar()
{
	constexpr float kTau = 6.2831853f;
	auto range = [this](float a_min, float a_max) { return a_min + (a_max - a_min) * NextShootingStarRandom(); };
	const float azimuth = NextShootingStarRandom() * kTau;
	const float elevation = range(0.35f, 1.2f);
	const float3 start{ std::cos(elevation) * std::cos(azimuth), std::cos(elevation) * std::sin(azimuth), std::sin(elevation) };
	const float3 east{ -std::sin(azimuth), std::cos(azimuth), 0.0f };
	const float3 north = start.Cross(east);
	const float heading = NextShootingStarRandom() * kTau;
	float3 direction = east * std::cos(heading) - north * (0.2f + 0.8f * std::abs(std::sin(heading)));
	direction.Normalize();
	const bool fireball = NextShootingStarRandom() < 0.08f;
	shootingStar.start = start;
	shootingStar.direction = direction;
	shootingStar.speed = range(0.45f, 1.1f);
	shootingStar.life = range(0.45f, 1.1f) * (fireball ? 1.5f : 1.0f);
	shootingStar.age = 0.0f;
	shootingStar.trail = range(0.1f, 0.28f);
	shootingStar.width = range(0.0011f, 0.002f) * (fireball ? 1.8f : 1.0f);
	shootingStar.brightness = range(4.0f, 10.0f) * (fireball ? 3.0f : 1.0f);
}

void ProceduralNightSky::UpdateShootingStar()
{
	const auto ui = globals::game::ui;
	if (ui && ui->GameIsPaused())
		return;
	const float deltaTime = std::clamp(RE::GetSecondsSinceLastFrame(), 0.0f, 0.1f);
	if (shootingStar.age < shootingStar.life) {
		shootingStar.age += deltaTime;
		return;
	}
	if (!settings.enabled || settings.shootingStarRate <= 0.0f || settings.shootingStarIntensity <= 0.0f)
		return;
	shootingStarTimer -= deltaTime;
	if (shootingStarTimer > 0.0f)
		return;
	SpawnShootingStar();
	shootingStarTimer = -std::log(std::max(1.0f - NextShootingStarRandom(), 1e-4f)) * 60.0f / settings.shootingStarRate;
}

void ProceduralNightSky::UpdateStarsLayers()
{
	starsShapes.clear();
	const auto sky = globals::game::sky;
	auto* node = sky && sky->stars ? sky->stars->stars.get() : nullptr;
	if (node) {
		RE::BSGeometry* largest = nullptr;
		bool hasStarField = false;
		for (auto& child : node->GetChildren()) {
			auto* geometry = child ? child->AsGeometry() : nullptr;
			if (!geometry)
				continue;
			const auto layer = ClassifyStarsShape(geometry);
			hasStarField = hasStarField || layer == StarsLayer::StarField;
			if (layer != StarsLayer::Constellations && (!largest || geometry->worldBound.radius > largest->worldBound.radius))
				largest = geometry;
			starsShapes.push_back({ geometry, layer.value_or(StarsLayer::Galaxy) });
		}
		if (!hasStarField) {
			for (auto& shape : starsShapes) {
				if (shape.geometry == largest)
					shape.layer = StarsLayer::StarField;
			}
		}
	}
	const bool active = loaded && settings.enabled && globals::shaderCache->IsEnabled();
	const bool hideGalaxy = active && (settings.galaxySource == kGalaxyProcedural || settings.galaxyIntensity <= 0.0f);
	const bool hideConstellations = active && !settings.showConstellations;
	auto wantsHidden = [&](const StarsShape& a_shape) {
		return a_shape.layer == StarsLayer::Constellations ? hideConstellations : a_shape.layer == StarsLayer::Galaxy && hideGalaxy;
	};
	for (auto* geometry : culledStarsShapes) {
		const auto shape = std::ranges::find(starsShapes, geometry, &StarsShape::geometry);
		if (shape != starsShapes.end())
			geometry->SetAppCulled(false);
	}
	culledStarsShapes.clear();
	for (const auto& shape : starsShapes) {
		if (wantsHidden(shape) && !shape.geometry->GetFlags().any(RE::NiAVObject::Flag::kHidden)) {
			shape.geometry->SetAppCulled(true);
			culledStarsShapes.push_back(shape.geometry);
		}
	}
}

std::optional<ProceduralNightSky::StarsLayer> ProceduralNightSky::GetStarsLayer(const RE::BSGeometry* a_geometry) const
{
	for (const auto& shape : starsShapes) {
		if (shape.geometry == a_geometry)
			return shape.layer;
	}
	return std::nullopt;
}

void ProceduralNightSky::Reset()
{
	UpdateShootingStar();
	UpdateStarsLayers();
}

void ProceduralNightSky::DrawSettings()
{
	ImGui::Checkbox(T(TKEY("enabled"), "Enabled"), &settings.enabled);
	if (auto _tt = Util::HoverTooltipWrapper())
		ImGui::TextWrapped("%s", T(TKEY("enabled_tooltip"), "Replaces vanilla stars and the Milky Way. Aurora and sun settings remain independent."));
	if (ImGui::TreeNodeEx(T(TKEY("stars"), "Stars"), ImGuiTreeNodeFlags_DefaultOpen)) {
		ImGui::SliderFloat(T(TKEY("star_intensity"), "Brightness"), &settings.starIntensity, 0.0f, 16.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp | ImGuiSliderFlags_Logarithmic);
		ImGui::SliderFloat(T(TKEY("star_twinkle"), "Twinkle"), &settings.starTwinkle, 0.0f, 1.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp);
		ImGui::SliderFloat(T(TKEY("shooting_star_rate"), "Shooting Stars Per Minute"), &settings.shootingStarRate, 0.0f, 20.0f, "%.1f", ImGuiSliderFlags_AlwaysClamp);
		if (auto _tt = Util::HoverTooltipWrapper())
			ImGui::TextWrapped("%s", T(TKEY("shooting_star_rate_tooltip"), "How often a shooting star crosses the sky. They only show where stars do, so clouds and daylight hide them. 0 turns them off."));
		ImGui::SliderFloat(T(TKEY("shooting_star_intensity"), "Shooting Star Brightness"), &settings.shootingStarIntensity, 0.0f, 4.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp);
		ImGui::Checkbox(T(TKEY("show_constellations"), "Show Constellations"), &settings.showConstellations);
		if (auto _tt = Util::HoverTooltipWrapper())
			ImGui::TextWrapped("%s", T(TKEY("show_constellations_tooltip"), "Draws the game's constellation textures over the procedural stars."));
		ImGui::TreePop();
	}
	if (ImGui::TreeNodeEx(T(TKEY("galaxy"), "Milky Way"), ImGuiTreeNodeFlags_DefaultOpen)) {
		const char* sources[] = { T(TKEY("galaxy_source_texture"), "Sky Texture"), T(TKEY("galaxy_source_procedural"), "Procedural") };
		ImGui::Combo(T(TKEY("galaxy_source"), "Milky Way Source"), &settings.galaxySource, sources, IM_ARRAYSIZE(sources));
		if (auto _tt = Util::HoverTooltipWrapper())
			ImGui::TextWrapped("%s", T(TKEY("galaxy_source_tooltip"), "Sky Texture keeps the game's Milky Way, or a replacer's, behind the procedural stars. Procedural draws star clouds and dust lanes instead."));
		ImGui::SliderFloat(T(TKEY("galaxy_intensity"), "Milky Way Brightness"), &settings.galaxyIntensity, 0.0f, 4.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp);
		if (auto _tt = Util::HoverTooltipWrapper())
			ImGui::TextWrapped("%s", T(TKEY("galaxy_intensity_tooltip"), "0 hides it."));
		{
			auto _ = Util::DisableGuard(settings.galaxySource != kGalaxyProcedural);
			ImGui::SliderFloat(T(TKEY("galaxy_dust"), "Dust Lanes"), &settings.galaxyDust, 0.0f, 2.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp);
			if (auto _tt = Util::HoverTooltipWrapper())
				ImGui::TextWrapped("%s", T(TKEY("galaxy_dust_tooltip"), "How dark the procedural Milky Way's dust lanes are. They also dim the stars behind them."));
			const char* styles[] = { T(TKEY("galaxy_style_natural"), "Natural"), T(TKEY("galaxy_style_astrophoto"), "Astrophoto"), T(TKEY("galaxy_style_neighbour"), "Neighbor Galaxy") };
			ImGui::Combo(T(TKEY("galaxy_style"), "Milky Way Style"), &settings.galaxyStyle, styles, IM_ARRAYSIZE(styles));
			if (auto _tt = Util::HoverTooltipWrapper())
				ImGui::TextWrapped("%s", T(TKEY("galaxy_style_tooltip"), "Natural is a faint band as the eye sees it from a dark site. Astrophoto is a long-exposure look with a golden core, blue arms, pink nebulae and deep dust. Neighbor Galaxy is Natural with a large spiral galaxy of its own in the sky."));
		}
		ImGui::SliderFloat(T(TKEY("galaxy_moon_washout"), "Moonlight Washout"), &settings.galaxyMoonWashout, 0.0f, 1.0f, "%.2f", ImGuiSliderFlags_AlwaysClamp);
		if (auto _tt = Util::HoverTooltipWrapper())
			ImGui::TextWrapped("%s", T(TKEY("galaxy_moon_washout_tooltip"), "How much bright moons hide the Milky Way. A full moon high in the sky hides most of it; a new moon or a set moon hides almost none. 0 turns it off."));
		ImGui::TreePop();
	}
}

void ProceduralNightSky::LoadSettings(json& o_json)
{
	settings = o_json;
	const Settings defaults{};
	auto sanitize = [](float& a_value, float a_default, float a_min, float a_max) {
		a_value = std::clamp(std::isfinite(a_value) ? a_value : a_default, a_min, a_max);
	};
	sanitize(settings.starIntensity, defaults.starIntensity, 0.0f, 16.0f);
	sanitize(settings.starTwinkle, defaults.starTwinkle, 0.0f, 1.0f);
	sanitize(settings.shootingStarRate, defaults.shootingStarRate, 0.0f, 20.0f);
	sanitize(settings.shootingStarIntensity, defaults.shootingStarIntensity, 0.0f, 4.0f);
	settings.galaxySource = std::clamp(settings.galaxySource, 0, static_cast<int>(kGalaxySourceCount) - 1);
	sanitize(settings.galaxyIntensity, defaults.galaxyIntensity, 0.0f, 4.0f);
	sanitize(settings.galaxyDust, defaults.galaxyDust, 0.0f, 2.0f);
	settings.galaxyStyle = std::clamp(settings.galaxyStyle, 0, static_cast<int>(kGalaxyStyleCount) - 1);
	sanitize(settings.galaxyMoonWashout, defaults.galaxyMoonWashout, 0.0f, 1.0f);
}

void ProceduralNightSky::SaveSettings(json& o_json) { o_json = settings; }
void ProceduralNightSky::RestoreDefaultSettings() { settings = {}; }

#undef I18N_KEY_PREFIX
