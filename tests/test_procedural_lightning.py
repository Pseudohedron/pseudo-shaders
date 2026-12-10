import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ProceduralLightningTests(unittest.TestCase):
    def setUp(self):
        self.header = (ROOT / "src/Features/ProceduralLightning.h").read_text()
        self.source = (ROOT / "src/Features/ProceduralLightning.cpp").read_text()

    def test_default_off_and_fail_closed_spawn(self):
        self.assertIn("bool Enabled = false;", self.header)
        self.assertIn("!a_sky || !globals::game::shadowState || globals::game::isVR", self.source)
        self.assertIn("Util::GetEyePosition(0)", self.source)
        self.assertIn("if (!loaded || !a_accumulator)", self.source)

    def test_engine_flash_is_read_only_and_uses_no_padding(self):
        self.assertNotIn("pad1CC", self.source)
        self.assertIn("a_sky && std::isfinite(a_sky->flash) && a_sky->flash > 0.0f", self.source)
        self.assertIn("if (active && !engineFlashActive)", self.source)
        self.assertIn("engineFlashActive = active;", self.source)
        self.assertNotRegex(self.source, r"a_sky->\w+\s*=(?!=)")
        self.assertNotIn("physicalSky", self.source)
        self.assertNotIn("PhysicalSky", self.source)

    def test_temporal_mask_is_only_max_blended_green_and_state_restored(self):
        self.assertNotIn("ClearRenderTargetView", self.source)
        self.assertNotIn("ClearTemporalMask", self.source)
        self.assertIn("mask.RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_GREEN;", self.source)
        self.assertIn("mask.BlendOp = D3D11_BLEND_OP_MAX;", self.source)
        self.assertIn("backup.Save(context);", self.source)
        self.assertIn("backup.Restore(context);", self.source)
        backup = (ROOT / "src/Features/Effects11/D3D11StateBackup.h").read_text()
        for restored in ("OMSetRenderTargets", "OMSetBlendState", "PSSetShaderResources", "VSSetShaderResources"):
            self.assertIn(restored, backup)

    def test_authored_tint_is_converted_only_in_pixel_shader(self):
        shaders = ROOT / "features/Procedural Lightning/Shaders/ProceduralLightning"
        vertex = (shaders / "BoltVS.hlsl").read_text()
        pixel = (shaders / "BoltPS.hlsl").read_text()
        common = (shaders / "Common.hlsli").read_text()
        self.assertEqual(vertex.count("output.Tint = float4(strike.Color.rgb,"), 2)
        self.assertNotIn("ColorManagement::SRGBToWorking", vertex)
        self.assertIn("nointerpolation float4 Tint", common)
        self.assertIn("input.Tint.rgb = ColorManagement::SRGBToWorking(input.Tint.rgb);", pixel)

    def test_shader_layout_sizes_and_license(self):
        common = (ROOT / "features/Procedural Lightning/Shaders/ProceduralLightning/Common.hlsli").read_text()
        match = re.search(r"cbuffer LightningFrame.*?\{(.*?)\};", common, re.S)
        assert match is not None
        sizes = {"Strike": 48, "float4": 16, "float2": 8, "float": 4, "uint": 4}
        fields = re.findall(r"(Strike|float4|float2|float|uint)\s+\w+(\[MaxStrikes\])?;", match[1])
        self.assertEqual(sum(sizes[kind] * (4 if array else 1) for kind, array in fields), 240)
        self.assertIn("static_assert(sizeof(FrameData) == 240);", self.header)
        license_text = (ROOT / "features/Procedural Lightning/Shaders/ProceduralLightning/LICENSE").read_text()
        self.assertIn("Copyright (c) 2026 Procedural Lightning Contributors", license_text)
        self.assertIn("Permission is hereby granted", license_text)


if __name__ == "__main__":
    unittest.main()
