"""Windows Vulkan Khronos layer probing and GPU capability profile simulation helpers."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

if os.name == "nt":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

LAYER_PROFILES = "VK_LAYER_KHRONOS_profiles"
LAYER_VALIDATION = "VK_LAYER_KHRONOS_validation"

AMD_D32FS8_PROFILE_ID = "VP_VIBLIVION_amd_d32fs8"
KHRONOS_PROFILES_SCHEMA = "https://schema.khronos.org/vulkan/profiles-0.8.1-243.json#"

GPU_PROFILE_SPECS: dict[str, tuple[str, ...]] = {
    "default": (),
    "amd_d32fs8": (LAYER_PROFILES,),
    "vk_validation": (LAYER_VALIDATION,),
    "amd_d32fs8_validation": (LAYER_VALIDATION, LAYER_PROFILES),
}

VALID_GPU_PROFILES = tuple(GPU_PROFILE_SPECS.keys())

_MANAGED_ENV_KEYS = (
    "VK_INSTANCE_LAYERS",
    "VK_KHRONOS_PROFILES_PROFILE_FILE",
    "VK_KHRONOS_PROFILES_PROFILE_NAME",
    "VK_KHRONOS_PROFILES_SIMULATE_CAPABILITIES",
    "VK_RHI_VALIDATION",
)

_WINDOWS_REGISTRY_LOCATIONS: tuple[tuple[str, str, str], ...] = (
    ("HKLM", r"SOFTWARE\Khronos\Vulkan\ExplicitLayers", "explicit"),
    ("HKCU", r"SOFTWARE\Khronos\Vulkan\ExplicitLayers", "explicit"),
    ("HKLM", r"SOFTWARE\Khronos\Vulkan\ImplicitLayers", "implicit"),
    ("HKCU", r"SOFTWARE\Khronos\Vulkan\ImplicitLayers", "implicit"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Khronos\Vulkan\ExplicitLayers", "explicit_wow64"),
    ("HKCU", r"SOFTWARE\WOW6432Node\Khronos\Vulkan\ExplicitLayers", "explicit_wow64"),
)

# Color / depth / compressed Vulkan formats queried by viblivion's VkFormats.cpp + VkInstance.cpp.
_COLOR_RT_FEATURES = [
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT",
    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT",
    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT",
    "VK_FORMAT_FEATURE_BLIT_SRC_BIT",
    "VK_FORMAT_FEATURE_BLIT_DST_BIT",
    "VK_FORMAT_FEATURE_TRANSFER_SRC_BIT",
    "VK_FORMAT_FEATURE_TRANSFER_DST_BIT",
]
_COLOR_SAMPLED_FEATURES = [
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT",
    "VK_FORMAT_FEATURE_TRANSFER_SRC_BIT",
    "VK_FORMAT_FEATURE_TRANSFER_DST_BIT",
]
_BCN_FEATURES = [
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT",
    "VK_FORMAT_FEATURE_TRANSFER_DST_BIT",
]
_DEPTH_ONLY_FEATURES = [
    "VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT",
    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
]


class VulkanLayerUnavailableError(RuntimeError):
    """Raised when a requested GPU profile requires a Khronos Vulkan layer not installed."""


def _read_windows_registry_layers() -> list[dict[str, Any]]:
    """Read Vulkan explicit/implicit layer manifest entries from HKLM/HKCU registry."""
    if winreg is None:
        return []

    roots = {
        "HKLM": winreg.HKEY_LOCAL_MACHINE,
        "HKCU": winreg.HKEY_CURRENT_USER,
    }
    entries: list[dict[str, Any]] = []
    for root_name, subkey, kind in _WINDOWS_REGISTRY_LOCATIONS:
        hkey = roots[root_name]
        try:
            with winreg.OpenKey(hkey, subkey) as key:
                idx = 0
                while True:
                    try:
                        val_name, val_data, _ = winreg.EnumValue(key, idx)
                    except OSError:
                        break
                    idx += 1
                    enabled = (val_data == 0) if isinstance(val_data, int) else True
                    entries.append(
                        {
                            "manifest_path": str(val_name),
                            "source": f"registry:{root_name}\\{subkey}",
                            "kind": kind,
                            "enabled": bool(enabled),
                        }
                    )
        except OSError:
            continue
    return entries


def _split_path_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for tok in raw.split(os.pathsep):
        cleaned = tok.strip().strip('"')
        if cleaned:
            out.append(cleaned)
    return out


def _default_system_layer_dirs(vulkan_sdk: str | None) -> list[tuple[Path, str]]:
    dirs: list[tuple[Path, str]] = []
    if vulkan_sdk:
        sdk_root = Path(vulkan_sdk)
        for sub in (
            "Bin",
            "Config",
            "Lib",
            "share/vulkan/explicit_layer.d",
            "etc/vulkan/explicit_layer.d",
            "",
        ):
            cand = sdk_root / sub if sub else sdk_root
            if cand.is_dir():
                dirs.append((cand, "vulkan_sdk"))

    for base in (Path(r"C:\VulkanSDK"), Path(r"C:\Program Files\LunarG\VulkanSDK")):
        if base.is_dir():
            for child in sorted(base.iterdir()):
                if not child.is_dir():
                    continue
                for sub in ("Bin", "Config", "Lib"):
                    cand = child / sub
                    if cand.is_dir():
                        dirs.append((cand, "system_sdk"))

    sys32 = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32"
    if sys32.is_dir():
        dirs.append((sys32, "system32"))
    return dirs


def _extract_manifest_layers(manifest_path: Path) -> list[dict[str, Any]]:
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    raw_layers: list[Any] = []
    if isinstance(payload.get("layer"), dict):
        raw_layers.append(payload["layer"])
    if isinstance(payload.get("layers"), list):
        raw_layers.extend(item for item in payload["layers"] if isinstance(item, dict))
    return raw_layers


def _resolve_library_path(manifest_path: Path, lib_raw: str | None) -> tuple[str | None, bool]:
    if not lib_raw:
        return None, True
    lib_p = Path(lib_raw)
    if not lib_p.is_absolute():
        lib_p = (manifest_path.parent / lib_p).resolve()
    return str(lib_p), lib_p.is_file()


def probe_vulkan_layers(
    *,
    env: Mapping[str, str] | None = None,
    registry_entries: Sequence[Mapping[str, Any]] | None = None,
    extra_search_dirs: Sequence[Path] | None = None,
    include_system_paths: bool = True,
) -> dict[str, Any]:
    """Probe installed Khronos Vulkan layers across Windows registry, SDK env, and system paths."""
    eff_env = os.environ if env is None else env
    vulkan_sdk = eff_env.get("VULKAN_SDK")
    vk_layer_dirs = [
        *_split_path_list(eff_env.get("VK_LAYER_PATH")),
        *_split_path_list(eff_env.get("VK_ADD_LAYER_PATH")),
    ]

    reg_list = (
        list(_read_windows_registry_layers())
        if registry_entries is None
        else [dict(r) for r in registry_entries]
    )

    candidate_manifests: list[tuple[Path, str, bool]] = []
    for entry in reg_list:
        mp = Path(str(entry["manifest_path"]))
        candidate_manifests.append(
            (mp, str(entry.get("source", "registry")), bool(entry.get("enabled", True)))
        )

    search_dirs: list[tuple[Path, str]] = []
    for raw_dir in vk_layer_dirs:
        p = Path(raw_dir)
        if p.is_dir():
            search_dirs.append((p, "vk_layer_path"))
    if include_system_paths:
        search_dirs.extend(_default_system_layer_dirs(vulkan_sdk))
    if extra_search_dirs:
        for p in extra_search_dirs:
            if Path(p).is_dir():
                search_dirs.append((Path(p), "extra_dir"))

    seen_manifest_paths: set[str] = set()
    for d_path, src in search_dirs:
        try:
            json_files = sorted(d_path.glob("*.json"))
        except OSError:
            continue
        for jf in json_files:
            if src == "system32":
                low = jf.name.lower()
                if "vklayer" not in low and "vk_layer" not in low and "khronos" not in low:
                    continue
            candidate_manifests.append((jf, src, True))

    layers: dict[str, dict[str, Any]] = {}
    for manifest_path, src, enabled in candidate_manifests:
        norm_key = f"{str(manifest_path).lower()}|{src}"
        if norm_key in seen_manifest_paths or not manifest_path.is_file():
            continue
        seen_manifest_paths.add(norm_key)

        for layer_obj in _extract_manifest_layers(manifest_path):
            name = str(layer_obj.get("name", "")).strip()
            if not name:
                continue
            lib_raw = layer_obj.get("library_path")
            lib_resolved, lib_exists = _resolve_library_path(
                manifest_path, str(lib_raw) if lib_raw is not None else None
            )
            avail = bool(enabled) and lib_exists
            existing = layers.get(name)
            if existing is None:
                layers[name] = {
                    "name": name,
                    "manifest_path": str(manifest_path),
                    "library_path": lib_resolved,
                    "library_exists": lib_exists,
                    "enabled": bool(enabled),
                    "available": avail,
                    "api_version": str(layer_obj.get("api_version", "")),
                    "implementation_version": str(layer_obj.get("implementation_version", "")),
                    "sources": [src],
                    "layer_dir": str(manifest_path.parent),
                }
            else:
                if src not in existing["sources"]:
                    existing["sources"].append(src)
                if avail and not existing["available"]:
                    existing.update(
                        {
                            "manifest_path": str(manifest_path),
                            "library_path": lib_resolved,
                            "library_exists": lib_exists,
                            "enabled": bool(enabled),
                            "available": True,
                            "layer_dir": str(manifest_path.parent),
                        }
                    )

    has_profiles = bool((layers.get(LAYER_PROFILES) or {}).get("available"))
    has_validation = bool((layers.get(LAYER_VALIDATION) or {}).get("available"))
    missing_khronos: list[str] = []
    if not has_profiles:
        missing_khronos.append(LAYER_PROFILES)
    if not has_validation:
        missing_khronos.append(LAYER_VALIDATION)

    return {
        "has_profiles_layer": has_profiles,
        "has_validation_layer": has_validation,
        "missing_khronos_layers": missing_khronos,
        "vulkan_sdk": vulkan_sdk,
        "vk_layer_path": vk_layer_dirs,
        "layer_search_dirs": [str(p) for p, _ in search_dirs],
        "registry_entries": reg_list,
        "layers": layers,
    }


def build_amd_d32fs8_profile_data() -> dict[str, Any]:
    """Return Khronos Profiles v0.8 schema payload disabling VK_FORMAT_D24_UNORM_S8_UINT."""
    formats: dict[str, Any] = {
        # Emulate AMD RDNA / Apple MoltenVK by stripping all features from D24_UNORM_S8_UINT
        # so VulkanInstance::ResolveFormat (VkInstance.cpp:477-484) and VulkanDevice::Init
        # (VkDevice.cpp:505-516) fall back to VK_FORMAT_D32_SFLOAT_S8_UINT.
        "VK_FORMAT_D24_UNORM_S8_UINT": {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": [],
                "bufferFeatures": [],
            }
        },
        "VK_FORMAT_D32_SFLOAT_S8_UINT": {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_DEPTH_ONLY_FEATURES),
                "bufferFeatures": [],
            }
        },
        "VK_FORMAT_D16_UNORM": {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_DEPTH_ONLY_FEATURES),
                "bufferFeatures": [],
            }
        },
        "VK_FORMAT_D32_SFLOAT": {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_DEPTH_ONLY_FEATURES),
                "bufferFeatures": [],
            }
        },
    }
    for fmt_name in (
        "VK_FORMAT_B8G8R8A8_UNORM",
        "VK_FORMAT_R8G8B8A8_UNORM",
        "VK_FORMAT_R5G6B5_UNORM_PACK16",
        "VK_FORMAT_A1R5G5B5_UNORM_PACK16",
        "VK_FORMAT_A4R4G4B4_UNORM_PACK16",
        "VK_FORMAT_A2R10G10B10_UNORM_PACK32",
        "VK_FORMAT_A2B10G10R10_UNORM_PACK32",
        "VK_FORMAT_R8_UNORM",
        "VK_FORMAT_R8G8_UNORM",
        "VK_FORMAT_R16_UNORM",
        "VK_FORMAT_R16G16_UNORM",
        "VK_FORMAT_R16G16B16A16_UNORM",
        "VK_FORMAT_R16_SFLOAT",
        "VK_FORMAT_R16G16_SFLOAT",
        "VK_FORMAT_R16G16B16A16_SFLOAT",
        "VK_FORMAT_R32_SFLOAT",
        "VK_FORMAT_R32G32_SFLOAT",
        "VK_FORMAT_R32G32B32A32_SFLOAT",
    ):
        formats[fmt_name] = {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_COLOR_RT_FEATURES),
                "bufferFeatures": [],
            }
        }
    for fmt_name in (
        "VK_FORMAT_R8G8_SNORM",
        "VK_FORMAT_R8G8B8A8_SNORM",
        "VK_FORMAT_R16G16_SNORM",
    ):
        formats[fmt_name] = {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_COLOR_SAMPLED_FEATURES),
                "bufferFeatures": [],
            }
        }
    for fmt_name in (
        "VK_FORMAT_BC1_RGBA_UNORM_BLOCK",
        "VK_FORMAT_BC2_UNORM_BLOCK",
        "VK_FORMAT_BC3_UNORM_BLOCK",
    ):
        formats[fmt_name] = {
            "VkFormatProperties": {
                "linearTilingFeatures": [],
                "optimalTilingFeatures": list(_BCN_FEATURES),
                "bufferFeatures": [],
            }
        }

    return {
        "$schema": KHRONOS_PROFILES_SCHEMA,
        "capabilities": {
            "required": {
                "extensions": {
                    "VK_KHR_swapchain": 1,
                    "VK_KHR_push_descriptor": 1,
                    "VK_KHR_dynamic_rendering": 1,
                    "VK_KHR_synchronization2": 1,
                    "VK_EXT_extended_dynamic_state": 1,
                    "VK_EXT_extended_dynamic_state2": 1,
                },
                "features": {
                    "VkPhysicalDeviceFeatures": {
                        "shaderClipDistance": True,
                        "textureCompressionBC": True,
                    },
                    "VkPhysicalDeviceVulkan12Features": {
                        "timelineSemaphore": True,
                    },
                    "VkPhysicalDeviceDynamicRenderingFeaturesKHR": {
                        "dynamicRendering": True,
                    },
                    "VkPhysicalDeviceSynchronization2FeaturesKHR": {
                        "synchronization2": True,
                    },
                    "VkPhysicalDeviceExtendedDynamicStateFeaturesEXT": {
                        "extendedDynamicState": True,
                    },
                    "VkPhysicalDeviceExtendedDynamicState2FeaturesEXT": {
                        "extendedDynamicState2": True,
                    },
                },
                "properties": {
                    "VkPhysicalDeviceProperties": {
                        "limits": {
                            "maxBoundDescriptorSets": 2,
                            "maxPerStageDescriptorSamplers": 16,
                            "maxPerStageDescriptorSampledImages": 16,
                            "maxDescriptorSetUniformBuffersDynamic": 4,
                            "maxUniformBufferRange": 16384,
                            "maxVertexInputAttributes": 16,
                            "maxVertexInputBindings": 17,
                            "maxColorAttachments": 4,
                            "maxClipDistances": 6,
                            "maxImageDimension2D": 4096,
                        }
                    },
                    "VkPhysicalDevicePushDescriptorPropertiesKHR": {
                        "maxPushDescriptors": 20,
                    },
                },
            },
            "amd_d32fs8_depth_fallback": {
                "formats": formats,
            },
        },
        "profiles": {
            AMD_D32FS8_PROFILE_ID: {
                "version": 1,
                "api-version": "1.2.0",
                "label": "Viblivion AMD RDNA / MoltenVK D32F_S8 Depth Fallback",
                "description": (
                    "Disables VK_FORMAT_D24_UNORM_S8_UINT optimal/linear/buffer tiling features "
                    "so VulkanInstance::ResolveFormat and VulkanDevice::Init fall back to "
                    "VK_FORMAT_D32_SFLOAT_S8_UINT for D24S8/D24X8/D24X4S4/D24FS8/INTZ."
                ),
                "contributors": {},
                "history": [
                    {
                        "revision": 1,
                        "date": "2026-12-06",
                        "author": "viblivion-qa",
                        "comment": "Emulate AMD RDNA / MoltenVK missing D24_UNORM_S8_UINT format support",
                    }
                ],
                "capabilities": [
                    "required",
                    "amd_d32fs8_depth_fallback",
                ],
            }
        },
    }


def generate_amd_d32fs8_profile_json(out_path: Path) -> Path:
    """Write a Khronos VK_LAYER_KHRONOS_profiles JSON disabling D24_UNORM_S8_UINT to `out_path`."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = build_amd_d32fs8_profile_data()
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return target


def _normalize_profile_name(profile_name: str) -> str:
    norm = str(profile_name or "").strip().lower()
    if norm not in GPU_PROFILE_SPECS:
        raise ValueError(
            f"Unsupported GPU profile {profile_name!r}; expected one of {VALID_GPU_PROFILES}"
        )
    return norm


def _append_layer_dirs_to_env(
    env: dict[str, str],
    required_layers: Sequence[str],
    probe: Mapping[str, Any],
) -> None:
    layers_map = probe.get("layers") or {}
    existing_dirs = _split_path_list(env.get("VK_LAYER_PATH"))
    seen_low = {d.lower() for d in existing_dirs}
    added = False
    for lname in required_layers:
        info = layers_map.get(lname)
        if not info:
            continue
        ldir = str(info.get("layer_dir", "")).strip()
        if ldir and ldir.lower() not in seen_low:
            existing_dirs.append(ldir)
            seen_low.add(ldir.lower())
            added = True
    if added:
        env["VK_LAYER_PATH"] = os.pathsep.join(existing_dirs)


def resolve_gpu_profile(
    profile_name: str,
    sandbox_dir: Path,
    base_env: Mapping[str, str] | None = None,
    *,
    validation_mode: str = "core",
    layer_probe: Mapping[str, Any] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Resolve Vulkan profile config, probe layer availability, and return env + metadata."""
    norm = _normalize_profile_name(profile_name)
    required_layers = GPU_PROFILE_SPECS[norm]
    env: dict[str, str] = dict(os.environ if base_env is None else base_env)
    for k in _MANAGED_ENV_KEYS:
        env.pop(k, None)

    probe = dict(probe_vulkan_layers(env=env) if layer_probe is None else layer_probe)
    layers_map = probe.get("layers") or {}
    missing_layers = [
        lname for lname in required_layers if not bool((layers_map.get(lname) or {}).get("available"))
    ]

    warnings: list[str] = []
    if missing_layers:
        msg = (
            f"GPU profile '{norm}' requires Vulkan layer(s) {missing_layers}, "
            "which were not found in Windows registry, VULKAN_SDK, VK_LAYER_PATH, or system paths. "
            "Install the LunarG Vulkan SDK or set VK_LAYER_PATH to the directory containing "
            "the Khronos layer JSON/DLL files."
        )
        if strict:
            raise VulkanLayerUnavailableError(msg)
        warnings.append(msg)

    profile_json_path: Path | None = None
    if norm in ("amd_d32fs8", "amd_d32fs8_validation"):
        profile_json_path = generate_amd_d32fs8_profile_json(Path(sandbox_dir) / "amd_d32fs8_profile.json")
        env["VK_KHRONOS_PROFILES_PROFILE_FILE"] = str(profile_json_path)
        env["VK_KHRONOS_PROFILES_PROFILE_NAME"] = AMD_D32FS8_PROFILE_ID
        env["VK_KHRONOS_PROFILES_SIMULATE_CAPABILITIES"] = "SIMULATE_FORMATS_BIT"

    if norm in ("vk_validation", "amd_d32fs8_validation"):
        env["VK_RHI_VALIDATION"] = str(validation_mode or "core").strip() or "core"

    if required_layers:
        # Place validation above profiles when both are active (RHI/README.md).
        env["VK_INSTANCE_LAYERS"] = ";".join(required_layers)
        _append_layer_dirs_to_env(env, required_layers, probe)

    return {
        "profile": norm,
        "env": env,
        "profile_json": str(profile_json_path) if profile_json_path is not None else None,
        "required_layers": list(required_layers),
        "missing_layers": missing_layers,
        "available": len(missing_layers) == 0,
        "warnings": warnings,
        "layer_probe": probe,
    }


def build_gpu_profile_env(
    profile_name: str,
    sandbox_dir: Path,
    base_env: Mapping[str, str] | None = None,
    *,
    validation_mode: str = "core",
    layer_probe: Mapping[str, Any] | None = None,
    strict: bool = True,
) -> dict[str, str]:
    """Build subprocess environment variables for a named GPU capability/validation profile."""
    resolved = resolve_gpu_profile(
        profile_name,
        sandbox_dir,
        base_env=base_env,
        validation_mode=validation_mode,
        layer_probe=layer_probe,
        strict=strict,
    )
    return dict(resolved["env"])
