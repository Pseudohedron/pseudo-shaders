"""Camera FX source contracts; engine timing and GPU output need in-game checks."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class CameraFXTests(unittest.TestCase):
    def test_default_disabled_and_engine_passthrough(self):
        self.assertIn("bool Enabled = false;", read("src/Features/CameraFX.h"))
        cpp = read("src/Features/CameraFX.cpp")
        self.assertIn("NLOHMANN_DEFINE_TYPE_NON_INTRUSIVE_WITH_DEFAULT", cpp)
        self.assertIn("return loaded && settings.Enabled && settings.ReplaceModifiers && ImageSpaceModifiers::IsSupported()", cpp)
        draw = cpp.split("void CameraFX::DrawBeforeInterface()", 1)[1]
        self.assertLess(draw.index("if (!settings.Enabled)"), draw.index("GetSceneTarget()"))
        self.assertLess(draw.index("if (REL::Module::IsVR())"), draw.index("nightEye.DrawBeforeInterface();"))
        shared = read("src/Features/ImageSpaceModifiers.cpp")
        self.assertIn("func(a_manager, a_multiply, a_add, a_mod, a_strength);", shared)
        self.assertIn("globals::features::cameraFX.TakesOverModifiers()", shared)

    def test_hooks_validate_modifier_sites_and_preserve_other_flow(self):
        shared = read("src/Features/ImageSpaceModifiers.cpp")
        self.assertEqual(shared.count("Util::VersionedRelocation::IsCallTo("), 2)
        self.assertLess(shared.index("IsCallTo("), shared.index("stl::write_vfunc"))
        self.assertIn("REL::Module::IsVR()", shared)
        self.assertIn("SKSE::GetTrampoline().free_size()", shared)
        hdr = read("src/Features/HDRDisplay.cpp")
        self.assertIn("globals::features::hdrDisplay.SetUIBuffer();\n\t\t\tglobals::features::cameraFX.DrawBeforeInterface();", hdr)
        cpp = read("src/Features/CameraFX.cpp")
        self.assertIn("worldPostProcessedFrame != state->frameCount", cpp)
        self.assertIn("lastDrawnFrame == state->frameCount", cpp)

    def test_heat_haze_omitted_and_sky_helpers_reused(self):
        weather = read("src/Features/CameraFX/WeatherLens.cpp")
        self.assertNotIn("HeatHaze", weather)
        self.assertNotIn("heatHaze", weather)
        self.assertIn("targets.heat = 0.0f;", weather)
        cpp = read("src/Features/CameraFX.cpp")
        self.assertIn("Util::GetSunDirection()", cpp)
        self.assertIn("Util::GetMoonDirection(moon)", cpp)
        self.assertIn("Util::Moon::GetPhaseIntensityFactor", cpp)
        self.assertIn("Util::Moon::GetPhaseFromTexture", cpp)
        self.assertIn("state->IsFullScreenMenuOpen()", cpp)

    def test_state_backup_restores_owned_slots(self):
        cpp = read("src/Features/CameraFX.cpp")
        backup = cpp.split("class StateBackup", 1)[1].split("class IndentScope", 1)[0]
        for name in ("RenderTargets", "BlendState", "DepthStencilState"):
            self.assertIn("OMGet" + name, backup)
            self.assertIn("OMSet" + name, backup)
        for stage in ("PS", "CS"):
            self.assertIn(stage + "GetConstantBuffers(0, 1", backup)
            self.assertIn(stage + "SetConstantBuffers(0, 1", backup)
        self.assertIn("PSSetShaderResources(0, kLensResourceCount", backup)
        self.assertIn("CSSetUnorderedAccessViews(0, 1", backup)
        self.assertIn("StateBackup backup(context);", cpp)


if __name__ == "__main__":
    unittest.main()
