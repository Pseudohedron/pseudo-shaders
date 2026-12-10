import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WaterCustomizationTests(unittest.TestCase):
    def block(self, pattern, text):
        match = re.search(pattern, text, re.S)
        assert match is not None, pattern
        return match[1]

    def test_buffer_layout_matches_hlsl_and_is_appended(self):
        header = (ROOT / "src/Features/WaterCustomization.h").read_text()
        shared = (ROOT / "package/Shaders/Common/SharedData.hlsli").read_text()
        cpp_fields = self.block(r"struct PerFrame\s*\{(.*?)\};", header)
        hlsl_fields = self.block(r"struct WaterCustomizationSettings\s*\{(.*?)\};", shared)

        def fields(text):
            return re.findall(r"\b(float|uint)\s+(\w+);", text)
        self.assertEqual(fields(cpp_fields), fields(hlsl_fields))
        self.assertEqual(len(fields(cpp_fields)) * 4, 64)
        feature_data = self.block(r"cbuffer FeatureData.*?\{(.*?)\};", shared)
        self.assertIn("HairBacklightingSettings hairBacklightingSettings;\n\t\tWaterCustomizationSettings waterCustomizationSettings;\n\t\tProceduralNightSkySettings proceduralNightSkySettings;", feature_data)

    def test_default_settings_are_neutral(self):
        header = (ROOT / "src/Features/WaterCustomization.h").read_text()
        settings = self.block(r"struct Settings\s*\{(.*?)\} settings;", header)
        values = dict(re.findall(r"\bfloat (\w+) = ([\d.]+)f;", settings))
        for name, value in values.items():
            self.assertEqual(float(value), 0.0 if name == "FresnelMin" else 1.0, name)
        self.assertIn("int ParallaxQuality = 16;", settings)
        self.assertIn("bool TracedReflections = false;", settings)
        source = (ROOT / "src/Features/WaterCustomization.cpp").read_text()
        self.assertIn("loaded && settings.Enabled ? settings : Settings{}", source)
        self.assertIn("loaded && settings.Enabled && !globals::game::isVR && s.TracedReflections", source)

    def test_existing_utility_controls_are_multiplied_not_replaced(self):
        water = (ROOT / "package/Shaders/Water.hlsl").read_text()
        for old, new in (("waterBrightness", "Brightness"), ("waterReflectionAmount", "ReflectionAmount"),
                         ("waterMuddiness", "Muddiness"), ("waterRefractionAmount", "RefractionAmount"),
                         ("waterSunSpecularMultiplier", "SunSpecularMultiplier"), ("waterWaveAmplitude", "WaveAmplitude")):
            self.assertIn(f"SharedData::csUtilitySettings.{old} * SharedData::waterCustomizationSettings.{new}", water)
        self.assertIn("return lerp(SharedData::waterCustomizationSettings.FresnelMin, SharedData::waterCustomizationSettings.FresnelMax, customizedFresnel);", water)
        parallax = (ROOT / "features/Water Effects/Shaders/WaterEffects/WaterParallax.hlsli").read_text()
        self.assertIn("waterParallaxQuality * ((float)SharedData::waterCustomizationSettings.ParallaxQuality / 16.0)", parallax)


if __name__ == "__main__":
    unittest.main()
