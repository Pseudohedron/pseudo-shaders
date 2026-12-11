"""Radiance Cascades source contracts; these do not replace runtime rendering tests."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = "features/Radiance Cascades/Shaders"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class RadianceCascadesTests(unittest.TestCase):
    def test_default_off_and_beta(self):
        self.assertIn("bool Enabled = false;", read("src/Features/RadianceCascades.h"))
        ini = read(FEATURE + "/Features/RadianceCascades.ini")
        self.assertRegex(ini, r"Beta = True")
        self.assertTrue((ROOT / "features/Radiance Cascades/CORE").exists())

    def test_buffer_appends_16_bytes_at_end(self):
        header = read("src/Features/RadianceCascades.h")
        shared = read("package/Shaders/Common/SharedData.hlsli")
        c = re.search(r"struct CommonBufferData\s*\{(.*?)\};", header, re.S)[1]
        h = re.search(r"struct RadianceCascadesSettings\s*\{(.*?)\};", shared, re.S)[1]
        self.assertEqual(re.findall(r"\b(uint|float)\s+(?:\w+)(?:\[2\])?;", c), ["uint", "float", "float"])
        self.assertRegex(h, r"uint ReplaceAmbient;[^\n]*\n\s*float AmbientKept;[^\n]*\n\s*float2 pad;")
        self.assertIn("static_assert(sizeof(CommonBufferData) == 16);", header)
        self.assertRegex(shared, r"NightEyeSettings nightEyeSettings;\s*RadianceCascadesSettings radianceCascadesSettings;\s*\};")
        packed = read("src/FeatureBuffer.cpp")
        self.assertIn("static_assert(totalSize == 4160)", packed)
        self.assertRegex(packed, r"nightEye.GetCommonBufferData\(\),\s*globals::features::radianceCascades.GetCommonBufferData\(\)\);")

    def test_disabled_buffer_is_zero_and_composite_is_define_gated(self):
        cpp = read("src/Features/RadianceCascades.cpp")
        self.assertRegex(cpp, r"if \(!replace\)\s*return \{\};")
        deferred = read("src/Deferred.cpp")
        self.assertEqual(deferred.count('{ "RADIANCE_CASCADES", nullptr }'), 2)
        self.assertIn("if (radianceCascades.loaded)\n\t\tradianceCascades.Draw();", deferred)
        composite = read("package/Shaders/DeferredCompositeCS.hlsl")
        self.assertIn("Texture2D<float4> RcTexture : register(t28);", composite)
        self.assertIn("Texture2D<unorm float3> RcAmbientTexture : register(t29);", composite)
        self.assertIn("RADIANCE_CASCADES_SLOT = 28", deferred)
        self.assertEqual(composite.count("RADIANCE_CASCADES"), composite.count("#if defined(RADIANCE_CASCADES)") + composite.count("#\tif defined(RADIANCE_CASCADES)"))

    def test_skylighting_grid_is_read_not_hardcoded(self):
        common = read(FEATURE + "/RadianceCascades/Common.hlsli")
        self.assertIn("skylightingSettings.ArrayDims", common)
        self.assertIn("skylightingSettings.ProbeArrayWorldSize", common)
        for path in Path(ROOT, FEATURE, "RadianceCascades").glob("*.hls*"):
            self.assertNotIn("kSkyDims", path.read_text(encoding="utf-8"), path.name)
        cpp = read("src/Features/RadianceCascades.cpp")
        self.assertIn("globals::features::skylighting.probeArrayDims", cpp)

    def test_game_ssao_only_taken_while_lighting(self):
        cpp = read("src/Features/RadianceCascades.cpp")
        self.assertIn("saoBlur->enableSAO = *gameSAO;", cpp)
        self.assertIn("gameSAO.reset();", cpp)

    def test_resources_and_shaders_are_allocated_lazily(self):
        cpp = read("src/Features/RadianceCascades.cpp").replace("\r\n", "\n")
        setup = re.search(r"void RadianceCascades::SetupResources\(\)\n\{(.*?)\n\}\n", cpp, re.S)[1]
        self.assertNotIn("MakeTexture", setup)
        self.assertNotIn("CompileShaders", setup)
        self.assertNotIn("SetupInteriorResources", setup)
        clear = re.search(r"void RadianceCascades::ClearShaderCache\(\)\n\{(.*?)\n\}\n", cpp, re.S)[1]
        self.assertNotIn("CompileShaders();", clear)
        ensure = re.search(r"bool RadianceCascades::EnsureResources\(\)\n\{(.*?)\n\}\n", cpp, re.S)[1]
        self.assertIn("AllocateResources();", ensure)
        self.assertIn("CompileShaders();", ensure)
        self.assertIn("unavailable = true;", ensure)
        draw = re.search(r"void RadianceCascades::Draw\(\)\n\{(.*?)\n\}\n", cpp, re.S)[1]
        self.assertRegex(draw, r"if \(!settings\.Enabled\)\s*unavailable = false;\s*else if \(!globals::state->isMapMenuOpen\)\s*EnsureResources\(\);")
        self.assertEqual(cpp.count("CompileShaders();"), 1)
        self.assertEqual(cpp.count("AllocateResources();"), 1)

    def test_deferred_binds_rc_only_when_resources_are_ready(self):
        cpp = read("src/Features/RadianceCascades.cpp")
        self.assertRegex(cpp, r"return packedReady \? texPacked->srv\.get\(\) : nullptr;")
        self.assertRegex(cpp, r"return packedReady && ambientReady \? texPackedAmbient->srv\.get\(\) : nullptr;")
        self.assertIn("return loaded && settings.Enabled && settings.LightScene && ShadersReady();", cpp)
        self.assertIn("packedReady = true;", cpp)
        deferred = read("src/Deferred.cpp")
        self.assertIn("radianceCascades.loaded ? radianceCascades.GetCompositeSRV() : nullptr", deferred)
        self.assertIn("radianceCascades.loaded ? radianceCascades.GetCompositeAmbientSRV() : nullptr", deferred)

    def test_registered_and_policy_entries(self):
        self.assertIn("&globals::features::radianceCascades,", read("src/Feature.cpp"))
        self.assertIn("RadianceCascades radianceCascades{};", read("src/Globals.cpp"))
        self.assertEqual(read("src/SceneSettingsPolicy.h").count('{ "RadianceCascades" },'), 2)

    def test_licence_and_assets_carried(self):
        folder = Path(ROOT, FEATURE, "RadianceCascades/CORTAO")
        self.assertIn("Copyright (c) 2026 Daniel Isheden", (folder / "LICENSE").read_text(encoding="utf-8"))
        self.assertTrue((folder / "OccluderLUT16.dds").exists())
        self.assertIn("CORTAO", read("package/SKSE/Plugins/CommunityShaders/Licenses/THIRD_PARTY.md"))


if __name__ == "__main__":
    unittest.main()
