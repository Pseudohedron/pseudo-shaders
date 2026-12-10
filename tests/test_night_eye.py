"""Night Eye source contracts; these do not replace runtime rendering tests."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class NightEyeTests(unittest.TestCase):
    def test_default_off_and_disabled_paths_are_neutral(self):
        self.assertIn("bool Enabled = false;", read("src/Features/NightEye.h"))
        cpp = read("src/Features/NightEye.cpp")
        self.assertIn("NLOHMANN_DEFINE_TYPE_NON_INTRUSIVE_WITH_DEFAULT", cpp)
        self.assertRegex(cpp, r"GetCommonBufferData\(\) const\s*\{\s*if \(!loaded \|\| !settings.Enabled \|\| !ImageSpaceModifiers::IsSupported\(\)\)\s*return \{\};")
        self.assertIn("if (!loaded || !settings.Enabled || !ImageSpaceModifiers::IsSupported() || activation <= 0.0f", cpp)
        self.assertIn("return loaded && settings.Enabled && a_modifier &&", cpp)
        self.assertIn("func(a_manager, a_multiply, a_add, a_mod, a_strength);", read("src/Features/ImageSpaceModifiers.cpp"))

    def test_vanilla_night_eye_applies_when_the_grade_cannot_run(self):
        cpp = read("src/Features/NightEye.cpp")
        replaces = cpp.split("bool NightEye::ReplacesImageSpaceModifier", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("IsGradeAvailable()", replaces)
        available = cpp.split("bool NightEye::IsGradeAvailable", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("gradeRetryFrame", available)
        self.assertIn("CanGradeScene()", available)
        can = cpp.split("bool NightEye::CanGradeScene", 1)[1].split("\n}\n", 1)[0]
        for check in ("postProcessReady", "SampleDesc.Count != 1", "D3D11_RTV_DIMENSION_TEXTURE2D", "CreateTexture2D(&description, nullptr, nullptr)"):
            self.assertIn(check, can)
        draw = cpp.split("void NightEye::DrawBeforeInterface", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("gradeRetryFrame.store", draw)
        self.assertIn("!RenderPostProcess(", draw)

    def test_four_new_bits_are_unique_mirrored_and_keep_existing_positions(self):
        cpp = read("src/State.h").split("enum class ExtraShaderDescriptors : uint32_t", 1)[1].split("};", 1)[0]
        hlsl = read("package/Shaders/Common/Permutation.hlsli").split("namespace ExtraFlags", 1)[1].split("namespace ExtraFeatureFlags", 1)[0]
        pattern = r"\b(\w+)\s*=\s*\(?1u?\s*<<\s*(\d+)"
        c, h = ({name: int(bit) for name, bit in re.findall(pattern, text)} for text in (cpp, hlsl))
        self.assertEqual(len(c), 32)
        self.assertEqual(len(set(c.values())), 32)
        self.assertEqual(set(c.values()), set(range(32)))
        for name, bit in c.items():
            self.assertEqual(h["InReflection" if name == "IsReflections" else name], bit)
        for name, bit in (("NightEyeEyeshine", 15), ("NightEyeMask", 16), ("NightEyeActorLow", 17), ("NightEyeActorHigh", 18), ("IsEye", 31), ("IsStarField", 7), ("IsGalaxyLayer", 8)):
            self.assertEqual(c[name], bit)
        cpp = read("src/Features/NightEye.cpp")
        self.assertIn("descriptor |= (found->second + 1u) * kActorLow;", cpp)
        self.assertIn("descriptor &= ~kAllFlags;", cpp)
        shader = read("features/Night Eye/Shaders/NightEye/NightEye.hlsli")
        self.assertIn("GetAffiliation() == 2", shader)
        self.assertIn("GetAffiliation() == 3", shader)

    def test_buffer_appends_80_bytes_after_byte_4064(self):
        cpp = read("src/Features/NightEye.h")
        shared = read("package/Shaders/Common/SharedData.hlsli")
        c_match = re.search(r"struct alignas\(16\) GeometrySettings\s*\{(.*?)\};", cpp, re.S)
        h_match = re.search(r"struct NightEyeSettings\s*\{(.*?)\};", shared, re.S)
        assert c_match is not None and h_match is not None
        c, h = c_match[1], h_match[1]

        def fields(text):
            return re.findall(r"\b(float4)\s+(\w+);", text)
        self.assertEqual(fields(c), fields(h))
        self.assertEqual(len(fields(c)) * 16, 80)
        self.assertRegex(shared, r"ProceduralNightSkySettings proceduralNightSkySettings;\s*NightEyeSettings nightEyeSettings;\s*RadianceCascadesSettings radianceCascadesSettings;\s*\};")
        packed = read("src/FeatureBuffer.cpp")
        self.assertIn("static_assert(totalSize == 4160)", packed)
        self.assertRegex(packed, r"proceduralNightSky.GetCommonBufferData\(\),\s*globals::features::nightEye.GetCommonBufferData\(\),\s*globals::features::radianceCascades.GetCommonBufferData\(\)\);")

    def test_mask_slot_excludes_landscape_and_fur_and_rebinds_each_draw(self):
        shader = read("features/Night Eye/Shaders/NightEye/NightEye.hlsli")
        self.assertIn("#if !defined(EFFECT) && !defined(LANDSCAPE) && !defined(FUR_SHELLS)\n\tTexture2D<float> EyeshineMask : register(t124);", shader)
        lighting = read("features/Night Eye/Shaders/NightEye/LightingPS.hlsli")
        self.assertIn("#if !defined(LANDSCAPE) && !defined(FUR_SHELLS)", lighting)
        cpp = read("src/Features/NightEye.cpp")
        self.assertIn("LightingFlags::LandscapeSeams", cpp)
        self.assertIn("LightingFlags::FurShells", cpp)
        self.assertIn("maskSlotAvailable ? GetEyeshineMask(a_pass) : nullptr", cpp)
        self.assertNotIn("boundMask", cpp)
        self.assertIn("PSSetShaderResources(kEyeshineMaskSlot, 1, &mask)", cpp)

    def test_ordering_and_frame_guards(self):
        cpp = read("src/Features/CameraFX.cpp").split("void CameraFX::DrawBeforeInterface()", 1)[1]
        self.assertLess(cpp.index("nightEye.DrawBeforeInterface();"), cpp.index("if (!loaded)"))
        cpp = read("src/Features/NightEye.cpp")
        self.assertIn("worldPostProcessedFrame != state->frameCount", cpp)
        self.assertIn("lastDrawnFrame == state->frameCount", cpp)
        self.assertIn("REL::Module::IsVR()", cpp)
        self.assertEqual(read("src/Hooks.cpp").count("nightEye.SetupGeometry(pass);"), 2)

    def test_core_shader_hunks_are_define_guarded_only(self):
        for path, count in (("package/Shaders/Lighting.hlsl", 2), ("package/Shaders/Effect.hlsl", 4)):
            current = read(path)
            blocks = re.findall(r"(?m)^#\s*if defined\(NIGHT_EYE\)\n#\s*include \"NightEye/[^\"]+\"\n#\s*endif\n", current)
            self.assertEqual(len(blocks), count, path)
            self.assertEqual(current.count('#\"NightEye/'), 0)
            self.assertEqual(current.count('include "NightEye/'), count)
        effect = read("features/Night Eye/Shaders/NightEye/EffectActor.hlsli")
        self.assertIn("Color::SceneGammaToLinear(lightColor)", effect)
        self.assertIn("Color::SceneLinearToGamma(nightEyeActorColor)", effect)
        for path in (ROOT / "features/Night Eye/Shaders/NightEye").glob("*.hlsli"):
            self.assertNotIn("PlacedEffect", path.read_text())
            self.assertNotIn("CharacterLightEquipment", path.read_text())

    def test_license_and_assets(self):
        notice = read("package/SKSE/Plugins/CommunityShaders/Licenses/THIRD_PARTY.md")
        self.assertIn("including the eyeshine masks", notice)
        self.assertIn("Aswordmaster", notice)
        self.assertIn("GPL-3.0-or-later with the Modding and Linking exceptions", notice)
        for path in (ROOT / "features/Night Eye/Shaders/NightEye").glob("*.hlsl*"):
            self.assertIn("SPDX-License-Identifier: GPL-3.0-or-later", path.read_text())
        assets = list((ROOT / "features/Night Eye/Shaders/NightEye/Eyeshine").glob("*.dds"))
        self.assertEqual(len(assets), 21)
        self.assertLess(sum(path.stat().st_size for path in assets), 32 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
