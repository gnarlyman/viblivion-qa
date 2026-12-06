"""Unit tests for Vulkan Khronos layer probing and GPU profile simulation."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from vibqa.compare.gpu_profiles import (
    AMD_D32FS8_PROFILE_ID,
    KHRONOS_PROFILES_SCHEMA,
    LAYER_PROFILES,
    LAYER_VALIDATION,
    VulkanLayerUnavailableError,
    build_gpu_profile_env,
    generate_amd_d32fs8_profile_json,
    probe_vulkan_layers,
    resolve_gpu_profile,
)


def _create_fake_layer(
    layer_dir: Path,
    *,
    filename: str,
    layer_name: str,
    dll_name: str,
    create_dll: bool = True,
) -> Path:
    layer_dir.mkdir(parents=True, exist_ok=True)
    if create_dll:
        (layer_dir / dll_name).write_bytes(b"MZ-VKLAYER")
    manifest = layer_dir / filename
    manifest.write_text(
        json.dumps(
            {
                "file_format_version": "1.2.0",
                "layer": {
                    "name": layer_name,
                    "type": "GLOBAL",
                    "library_path": f".\\{dll_name}",
                    "api_version": "1.3.290",
                    "implementation_version": "1",
                },
            }
        ),
        encoding="utf-8",
    )
    return manifest


def test_probe_vulkan_layers_registry_and_env_dirs(tmp_path: Path) -> None:
    reg_dir = tmp_path / "reg_layers"
    reg_manifest = _create_fake_layer(
        reg_dir,
        filename="VkLayer_khronos_validation.json",
        layer_name=LAYER_VALIDATION,
        dll_name="VkLayer_khronos_validation.dll",
        create_dll=True,
    )

    # Disabled registry layer or missing DLL should not mark available=True
    missing_dll_manifest = _create_fake_layer(
        tmp_path / "broken",
        filename="VkLayer_broken.json",
        layer_name="VK_LAYER_BROKEN",
        dll_name="VkLayer_broken.dll",
        create_dll=False,
    )

    sdk_bin = tmp_path / "sdk" / "Bin"
    _create_fake_layer(
        sdk_bin,
        filename="VkLayer_khronos_profiles.json",
        layer_name=LAYER_PROFILES,
        dll_name="VkLayer_khronos_profiles.dll",
        create_dll=True,
    )

    # Multi-layer manifest via extra dir
    extra_dir = tmp_path / "extra"
    extra_dir.mkdir(parents=True)
    (extra_dir / "multi.json").write_text(
        json.dumps(
            {
                "file_format_version": "1.2.0",
                "layers": [
                    {
                        "name": "VK_LAYER_EXTRA_ONE",
                        "type": "INSTANCE",
                        "library_path": "",
                        "api_version": "1.2.0",
                        "implementation_version": "1",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    probe = probe_vulkan_layers(
        env={"VK_LAYER_PATH": str(sdk_bin)},
        registry_entries=[
            {"manifest_path": str(reg_manifest), "source": "registry:HKLM", "enabled": True},
            {"manifest_path": str(missing_dll_manifest), "source": "registry:HKCU", "enabled": True},
        ],
        extra_search_dirs=[extra_dir],
        include_system_paths=False,
    )

    assert probe["has_validation_layer"] is True
    assert probe["has_profiles_layer"] is True
    assert probe["missing_khronos_layers"] == []
    assert probe["layers"][LAYER_VALIDATION]["available"] is True
    assert probe["layers"][LAYER_PROFILES]["available"] is True
    assert probe["layers"]["VK_LAYER_BROKEN"]["available"] is False
    assert probe["layers"]["VK_LAYER_BROKEN"]["library_exists"] is False
    assert probe["layers"]["VK_LAYER_EXTRA_ONE"]["available"] is True


def test_probe_vulkan_layers_vulkan_sdk_discovery(tmp_path: Path) -> None:
    sdk_root = tmp_path / "VulkanSDK" / "1.3.290.0"
    _create_fake_layer(
        sdk_root / "Bin",
        filename="VkLayer_khronos_profiles.json",
        layer_name=LAYER_PROFILES,
        dll_name="VkLayer_khronos_profiles.dll",
    )

    probe = probe_vulkan_layers(
        env={"VULKAN_SDK": str(sdk_root)},
        registry_entries=[],
        include_system_paths=True,
    )
    assert probe["vulkan_sdk"] == str(sdk_root)
    assert probe["has_profiles_layer"] is True
    assert probe["has_validation_layer"] is False
    assert probe["missing_khronos_layers"] == [LAYER_VALIDATION]


def test_generate_amd_d32fs8_profile_json_matches_viblivion_format_checks(tmp_path: Path) -> None:
    out_file = tmp_path / "sub" / "amd_d32fs8.json"
    written = generate_amd_d32fs8_profile_json(out_file)
    assert written == out_file
    assert out_file.is_file()

    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["$schema"] == KHRONOS_PROFILES_SCHEMA

    profile = data["profiles"][AMD_D32FS8_PROFILE_ID]
    assert profile["api-version"] == "1.2.0"
    assert profile["capabilities"] == ["required", "amd_d32fs8_depth_fallback"]

    formats = data["capabilities"]["amd_d32fs8_depth_fallback"]["formats"]
    d24_props = formats["VK_FORMAT_D24_UNORM_S8_UINT"]["VkFormatProperties"]
    assert d24_props["linearTilingFeatures"] == []
    assert d24_props["optimalTilingFeatures"] == []
    assert d24_props["bufferFeatures"] == []

    d32_props = formats["VK_FORMAT_D32_SFLOAT_S8_UINT"]["VkFormatProperties"]
    assert "VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT" in d32_props["optimalTilingFeatures"]
    assert "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT" in d32_props["optimalTilingFeatures"]

    req_exts = data["capabilities"]["required"]["extensions"]
    for ext in (
        "VK_KHR_swapchain",
        "VK_KHR_push_descriptor",
        "VK_KHR_dynamic_rendering",
        "VK_KHR_synchronization2",
        "VK_EXT_extended_dynamic_state",
    ):
        assert req_exts[ext] == 1

    # Verify against real viblivion VkInstance.cpp format fallback logic if present
    from vibqa.config import DEFAULT_REPO_ROOT

    vk_inst = DEFAULT_REPO_ROOT.parent / "viblivion" / "src" / "RHI" / "Vulkan" / "VkInstance.cpp"
    if vk_inst.is_file():
        src_txt = vk_inst.read_text(encoding="utf-8", errors="replace")
        assert "VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT" in src_txt
        assert "VK_FORMAT_D32_SFLOAT_S8_UINT" in src_txt


def test_build_gpu_profile_env_all_modes_and_missing_layer_behavior(tmp_path: Path) -> None:
    sdk_dir = tmp_path / "vk_layers"
    _create_fake_layer(
        sdk_dir,
        filename="VkLayer_khronos_profiles.json",
        layer_name=LAYER_PROFILES,
        dll_name="VkLayer_khronos_profiles.dll",
    )
    _create_fake_layer(
        sdk_dir,
        filename="VkLayer_khronos_validation.json",
        layer_name=LAYER_VALIDATION,
        dll_name="VkLayer_khronos_validation.dll",
    )
    full_probe = probe_vulkan_layers(
        env={"VK_LAYER_PATH": str(sdk_dir)},
        registry_entries=[],
        include_system_paths=False,
    )
    empty_probe = probe_vulkan_layers(
        env={},
        registry_entries=[],
        include_system_paths=False,
    )

    sandbox_dir = tmp_path / "sb"
    sandbox_dir.mkdir()
    dirty_base = {
        "PATH": "C:\\Windows\\System32",
        "VK_INSTANCE_LAYERS": "STALE_LAYER",
        "VK_RHI_VALIDATION": "gpuav",
        "VK_KHRONOS_PROFILES_PROFILE_FILE": "stale.json",
    }

    # 1. default strips stale layer/validation env vars and works even with empty probe
    env_def = build_gpu_profile_env("default", sandbox_dir, base_env=dirty_base, layer_probe=empty_probe)
    assert env_def["PATH"] == "C:\\Windows\\System32"
    assert "VK_INSTANCE_LAYERS" not in env_def
    assert "VK_RHI_VALIDATION" not in env_def
    assert "VK_KHRONOS_PROFILES_PROFILE_FILE" not in env_def

    # 2. amd_d32fs8 generates JSON + enables VK_LAYER_KHRONOS_profiles + populates VK_LAYER_PATH
    env_amd = build_gpu_profile_env("amd_d32fs8", sandbox_dir, base_env=dirty_base, layer_probe=full_probe)
    prof_path = sandbox_dir / "amd_d32fs8_profile.json"
    assert prof_path.is_file()
    assert env_amd["VK_INSTANCE_LAYERS"] == LAYER_PROFILES
    assert env_amd["VK_KHRONOS_PROFILES_PROFILE_FILE"] == str(prof_path)
    assert env_amd["VK_KHRONOS_PROFILES_PROFILE_NAME"] == AMD_D32FS8_PROFILE_ID
    assert env_amd["VK_KHRONOS_PROFILES_SIMULATE_CAPABILITIES"] == "SIMULATE_FORMATS_BIT"
    assert str(sdk_dir) in env_amd["VK_LAYER_PATH"].split(os.pathsep)
    assert "VK_RHI_VALIDATION" not in env_amd

    # 3. vk_validation enables VK_RHI_VALIDATION + VK_LAYER_KHRONOS_validation
    env_val = build_gpu_profile_env(
        "vk_validation",
        sandbox_dir,
        base_env=dirty_base,
        validation_mode="sync",
        layer_probe=full_probe,
    )
    assert env_val["VK_RHI_VALIDATION"] == "sync"
    assert env_val["VK_INSTANCE_LAYERS"] == LAYER_VALIDATION
    assert "VK_KHRONOS_PROFILES_PROFILE_FILE" not in env_val

    # 4. amd_d32fs8_validation places validation ABOVE profiles
    env_both = build_gpu_profile_env(
        "amd_d32fs8_validation", sandbox_dir, base_env=dirty_base, layer_probe=full_probe
    )
    assert env_both["VK_RHI_VALIDATION"] == "core"
    assert env_both["VK_INSTANCE_LAYERS"] == f"{LAYER_VALIDATION};{LAYER_PROFILES}"
    assert env_both["VK_KHRONOS_PROFILES_PROFILE_FILE"] == str(prof_path)

    # 5. Missing layers raise VulkanLayerUnavailableError in strict mode, warn when strict=False
    with pytest.raises(VulkanLayerUnavailableError, match=LAYER_PROFILES):
        build_gpu_profile_env("amd_d32fs8", sandbox_dir, base_env=dirty_base, layer_probe=empty_probe)

    resolved_warn = resolve_gpu_profile(
        "amd_d32fs8_validation",
        sandbox_dir,
        base_env=dirty_base,
        layer_probe=empty_probe,
        strict=False,
    )
    assert resolved_warn["available"] is False
    assert resolved_warn["missing_layers"] == [LAYER_VALIDATION, LAYER_PROFILES]
    assert len(resolved_warn["warnings"]) == 1
    assert resolved_warn["env"]["VK_INSTANCE_LAYERS"] == f"{LAYER_VALIDATION};{LAYER_PROFILES}"

    with pytest.raises(ValueError, match="Unsupported GPU profile"):
        build_gpu_profile_env("bogus_profile", sandbox_dir, layer_probe=full_probe)


def test_probe_real_machine_read_only() -> None:
    """Read-only probe against the live Windows host must always return valid schema."""
    probe = probe_vulkan_layers()
    assert isinstance(probe["has_profiles_layer"], bool)
    assert isinstance(probe["has_validation_layer"], bool)
    assert isinstance(probe["missing_khronos_layers"], list)
    assert isinstance(probe["layers"], dict)
    for info in probe["layers"].values():
        assert "manifest_path" in info
        assert "available" in info
