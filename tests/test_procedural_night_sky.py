"""Source contracts for the Night Sky port; these do not replace in-game tests."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class ProceduralNightSkyTests(unittest.TestCase):
    def test_buffer_is_matching_64_bytes_appended_after_water(self):
        header = read("src/Features/ProceduralNightSky.h")
        shared = read("package/Shaders/Common/SharedData.hlsli")
        cpp_match = re.search(r"struct alignas\(16\) PerFrameData\s*\{(.*?)\};", header, re.S)
        hlsl_match = re.search(r"struct ProceduralNightSkySettings\s*\{(.*?)\};", shared, re.S)
        assert cpp_match is not None and hlsl_match is not None
        cpp, hlsl = cpp_match[1], hlsl_match[1]

        def fields(text):
            return re.findall(r"\b(uint|float[234]?)\s+(\w+);", text)
        self.assertEqual(fields(cpp), fields(hlsl))
        sizes = {"uint": 4, "float": 4, "float3": 12}
        self.assertEqual(sum(sizes[t] for t, _ in fields(cpp)), 64)
        self.assertIn("sizeof(PerFrameData) == 64", header)
        self.assertRegex(shared, r"WaterCustomizationSettings waterCustomizationSettings;\s*ProceduralNightSkySettings proceduralNightSkySettings;\s*NightEyeSettings nightEyeSettings;\s*RadianceCascadesSettings radianceCascadesSettings;\s*\};")
        packed = read("src/FeatureBuffer.cpp")
        self.assertIn("static_assert(totalSize == 4160)", packed)
        self.assertRegex(packed, r"waterCustomization.GetCommonBufferData\(\),\s*globals::features::proceduralNightSky.GetCommonBufferData\(\),\s*globals::features::nightEye.GetCommonBufferData\(\),\s*globals::features::radianceCascades.GetCommonBufferData\(\)\);")

    def test_default_off_and_runtime_passthrough(self):
        header = read("src/Features/ProceduralNightSky.h")
        cpp = read("src/Features/ProceduralNightSky.cpp")
        sky = read("package/Shaders/Sky.hlsl")
        self.assertIn("bool enabled = false;", header)
        self.assertRegex(cpp, r"PerFrameData data\{\};\s*if \(!loaded \|\| !settings.enabled\)\s*return data;")
        self.assertIn("NLOHMANN_DEFINE_TYPE_NON_INTRUSIVE_WITH_DEFAULT", cpp)
        self.assertIn("const bool active = loaded && settings.enabled && globals::shaderCache->IsEnabled();", cpp)
        self.assertIn("bool proceduralNightSkyActive = SharedData::proceduralNightSkySettings.enabled && (Permutation::ExtraShaderDescriptor & (Permutation::ExtraFlags::InWorld | Permutation::ExtraFlags::InReflection));", sky)
        self.assertIn("bool proceduralStarField = proceduralNightSkyActive &&", sky)
        self.assertIn("if (proceduralNightSkyActive && (Permutation::ExtraShaderDescriptor & Permutation::ExtraFlags::IsGalaxyLayer))", sky)
        self.assertRegex(sky, r"(?s)\[branch\] if \(proceduralStarField\).*?psout.Color = ProceduralNightSky::Shade")
        self.assertIn("psout.Color.w = input.TexCoord2.x * (baseColor.w * input.Color.w);", sky)

    def test_aurora_omitted_and_sun_and_existing_aurora_preserved(self):
        cpp = read("src/Features/ProceduralNightSky.cpp")
        header = read("src/Features/ProceduralNightSky.h")
        shader = read("features/Procedural Night Sky/Shaders/ProceduralNightSky/ProceduralNightSky.hlsli")
        for token in ("auroraIntensity", "EvaluateAurora", "auroraRoot", "PostPostLoad", "detour_thunk", "RenderEffects"):
            self.assertNotIn(token, cpp + header + shader)
        for name in ("AuroraPS.hlsl", "AuroraVS.hlsl"):
            self.assertFalse((ROOT / "features/Procedural Night Sky/Shaders/ProceduralNightSky" / name).exists())
        sky = read("package/Shaders/Sky.hlsl")
        for token in ("ProceduralAurora::Render", "SharedData::proceduralAuroraSettings", "ProceduralSun::ToAdditiveBlend", "SharedData::enbSettings.ProceduralSunDiskRadiance", "moonDiscRadiance"):
            self.assertIn(token, sky)
        self.assertIn("ExtraShaderDescriptors::IsAurora", read("src/State.cpp"))

    def test_permutation_bits_are_free_and_mirrored(self):
        cpp = read("src/State.h").split("enum class ExtraShaderDescriptors : uint32_t", 1)[1].split("};", 1)[0]
        hlsl = read("package/Shaders/Common/Permutation.hlsli").split("namespace ExtraFlags", 1)[1].split("namespace ExtraFeatureFlags", 1)[0]
        def bits(text):
            return {name: int(bit) for name, bit in re.findall(r"\b(\w+)\s*=\s*\(?1u?\s*<<\s*(\d+)", text)}
        c, h = bits(cpp), bits(hlsl)
        self.assertEqual(len(c.values()), len(set(c.values())))
        self.assertEqual(len(h.values()), len(set(h.values())))
        for name, bit in (("IsStarField", 7), ("IsGalaxyLayer", 8), ("IsAurora", 10), ("NoFoliageTint", 24), ("NoSnow", 25), ("CaptureReflectionRadiance", 26), ("GammaRenderTarget", 27)):
            self.assertEqual(c[name], bit)
            self.assertEqual(h[name], bit)
        state = read("src/State.cpp").split("void State::UpdateSkyShaderPermutation", 1)[1].split("void State::UpdateEffectShaderPermutation", 1)[0]
        self.assertLess(state.index("ExtraShaderDescriptors::IsStarField"), state.index("if (!a_pass"))
        self.assertIn("GetStarsLayer(a_pass->geometry)", state)

    def test_moon_washout_uses_existing_phase_and_visibility(self):
        cpp = read("src/Features/ProceduralNightSky.cpp")
        for token in ("Util::Moon::GetFacingAxis", "Util::Moon::GetPhaseIntensityFactor", "Util::Moon::GetPhaseFromTexture", "phase * std::clamp(prop->kBlendColor.alpha, 0.0f, 1.0f)", "Flag::kHidden", "kMaxMoonWashout = 0.85f"):
            self.assertIn(token, cpp)
        self.assertNotIn("physSkyData", cpp)
        self.assertNotIn("moonDisc", cpp)

    def test_owns_only_its_culling_and_restores_when_disabled(self):
        cpp = read("src/Features/ProceduralNightSky.cpp")
        self.assertRegex(cpp, r"(?s)for \(auto\* geometry : culledStarsShapes\).*?if \(shape != starsShapes.end\(\)\)\s*geometry->SetAppCulled\(false\);")
        self.assertIn("wantsHidden(shape) && !shape.geometry->GetFlags().any(RE::NiAVObject::Flag::kHidden)", cpp)

    def test_no_new_shader_registers_or_standalone_pass(self):
        shader = read("features/Procedural Night Sky/Shaders/ProceduralNightSky/ProceduralNightSky.hlsli")
        self.assertNotIn("register(", shader)
        cpp = read("src/Features/ProceduralNightSky.cpp")
        self.assertNotIn("CompileShader", cpp)
        config = read(".github/configs/shader-validation.yaml")
        self.assertEqual(config.count("- PROCEDURAL_NIGHT_SKY"), 3)


if __name__ == "__main__":
    unittest.main()
