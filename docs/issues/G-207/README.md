# G-207: When the graphics device cannot be created, the game crashes instead of saying why

| Field | Value |
| --- | --- |
| **ID** | `G-207` |
| **Found by** | `vibqa crashes`, run `V#15031` (`s_look_around`), 2026-12-27 01:09 (local time) |
| **Domain** | Game Issue (`viblivion`) / Rendering, Vulkan start |
| **Severity** | Low: the game could not have started anyway. The crash hides the reason. |
| **Build** | 387 (`fix-g202-havok-thread-memory-cell-loader`, a local test build). The same code is in the source of 385 (`715235c33`). |
| **PR relation** | [gnarlyman/viblivion#91](https://github.com/gnarlyman/viblivion/pull/91), open there until it goes upstream |
| **Status** | **FIXED by [gnarlyman/viblivion#91](https://github.com/gnarlyman/viblivion/pull/91), in build 392.** Clean on build 391, 392: start without `shaderc_shared.dll`. The pull request calls it G-206. Cause proven from the dump, the log and the source. Not reproduced by hand yet. |

## What happened

The first run of build 387 found no `shaderc_shared.dll`. `RHI.log` ends with:

```text
Vulkan: device creation failed: shader compiler: could not load shaderc_shared.dll
Vulkan: device Release -> 0 from ...
```

Then the game crashed (`0xC0000005`, `Oblivion64.exe+0x7a49a8`). Later runs of the same build started normally (`V#15035`, `V#15039`). Why the DLL was missing in that one run is not known. It has nothing to do with the G-202 fix in that build.

```text
rhi::vk::VulkanDevice::ApiReset +0x48          VkFront.cpp:201
rhi::vk::VulkanDevice::~VulkanDevice           VkDevice.cpp:97
rhi::vk::VulkanDevice::Release                 VkDevice.cpp:81
rhi::vk::VulkanInstance::CreateDevice          VkInstance.cpp:678
NiDX9Renderer::Initialize                      NiDX9Renderer.cpp:2416
```

## Cause

`VulkanDevice::Init` sets the pointers in `m_kApi` to null only near its end (`VkDevice.cpp:643` to `650`). When it fails before that, but after `m_hDevice` exists, `CreateDevice` releases the device. The destructor sees `m_hDevice`, calls `ApiReset`, and that releases pointers that were never set.

## Suggested fix

Clear `m_kApi` in the constructor (or declare it as `m_kApi{}`), so that a failed start ends in `D3DERR_NOTAVAILABLE` as intended.

## To reproduce (not tried yet)

1. In a copy of the game folder, rename `shaderc_shared.dll`.
2. Start `Oblivion64.exe`. It crashes at the start.

**Dump:** `F:\ViblivionQA\dumps\kept\vib_run_15031\Oblivion64.exe.15248.dmp`
